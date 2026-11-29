"""Drives a simulated 2.11BSD machine through its console."""

from __future__ import annotations

import binascii
import contextlib
import re
import sys
import time
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Protocol

import pexpect

# Not simh.ini, which Open SIMH runs at startup from the current directory.
SIMH_CONFIG = Path(__file__).parent.parent / "build.ini"

SHELL_PROMPT = "# "
SIM_PROMPT = "sim> "
BOOT_PROMPT = ": "
LOGIN_PROMPT = "login: "
CONTROL_D = "\x04"
CONTROL_E = "\x05"

DEFAULT_TIMEOUT_SECONDS = 600.0
LONG_TIMEOUT_SECONDS = 3600.0

# The typed command shows "$?" here, so only the shell's answer has digits.
STATUS_COMMAND = "echo STATUS=$?=END"
STATUS_PATTERN = re.compile(r"STATUS=(\d+)=END")

UU_LINE_BYTES = 45
UU_FILE_MODE = "644"
# A line's first character is its byte count plus UU_COUNT_BASE, modulo 64, and
# each UU_BYTES_PER_GROUP bytes take UU_CHARS_PER_GROUP characters.
UU_COUNT_BASE = ord(" ")
UU_COUNT_MASK = 0o77
UU_BYTES_PER_GROUP = 3
UU_CHARS_PER_GROUP = 4
# The name read_file asks uuencode to put on its "begin" line; unused.
UU_REMOTE_NAME = "data"
UU_BEGIN_PATTERN = re.compile(rf"\nbegin [0-7]+ {UU_REMOTE_NAME}\r?\n")
UU_END = "\nend"
# read_file's index of STATUS_PATTERN in what it waits for after the command.
READ_FAILED = 1

# What the guest kernel prints when it loses memory from a full resource map
# or panics.  Neither can come from uuencoded data, which has no lowercase.
KERNEL_TROUBLE_PATTERN = re.compile(
    r"(?:\w+: )?overflow, lost \d+ clicks[^\r\n]*|panic: [^\r\n]*"
)
# Output _ConsoleLog keeps from one chunk to the next, so that it finds a
# message split between chunks; longer than the messages' fixed text.
KERNEL_TROUBLE_CARRY = 80

# sum(1)'s BSD checksum: a 16-bit sum that rotates right before each byte.
SUM_BITS = 16
SUM_MASK = (1 << SUM_BITS) - 1


class ConsoleError(RuntimeError):
    """The guest failed a command or stopped answering."""


def uuencode(data: bytes, remote_path: str) -> list[str]:
    """Returns the uuencoded lines that make uudecode write remote_path."""
    chunks = (
        data[start : start + UU_LINE_BYTES]
        for start in range(0, len(data), UU_LINE_BYTES)
    )
    body = (
        binascii.b2a_uu(chunk, backtick=True).decode("ascii").rstrip("\n")
        for chunk in chunks
    )
    return [f"begin {UU_FILE_MODE} {remote_path}", *body, "`", "end"]


def _uu_line_text(line: str) -> str:
    """Returns line without what follows the characters its count needs.

    2.11BSD's uuencode pads a short last line to a whole group with leftover
    bytes, which binascii rejects.
    """
    count = (ord(line[0]) - UU_COUNT_BASE) & UU_COUNT_MASK
    return line[
        : 1
        + (count * UU_CHARS_PER_GROUP + UU_BYTES_PER_GROUP - 1) // UU_BYTES_PER_GROUP
    ]


def uudecode(body: str) -> bytes:
    """Decodes the lines between uuencode's "begin" and "end" lines."""
    lines = body.replace("\r", "").split("\n")
    return b"".join(binascii.a2b_uu(_uu_line_text(line)) for line in lines if line)


def bsd_sum(data: bytes) -> int:
    """Returns the checksum that 2.11BSD's sum(1) prints for data."""
    checksum = 0
    for byte in data:
        checksum = (checksum >> 1) | ((checksum & 1) << (SUM_BITS - 1))
        checksum = (checksum + byte) & SUM_MASK
    return checksum


class _Echo(Protocol):
    """Where pexpect can copy output: what its own logfile type requires."""

    def write(self, text: str, /) -> object: ...

    def flush(self) -> object: ...


class _ConsoleLog:
    """The guest's output as it arrives: copied to echo, if any, and scanned
    once for kernel trouble, which raises ConsoleError at once."""

    def __init__(self, echo: _Echo | None) -> None:
        self.echo = echo
        self._carry = ""

    def write(self, text: str) -> None:
        if self.echo is not None:
            self.echo.write(text)
        window = self._carry + text
        self._carry = window[-KERNEL_TROUBLE_CARRY:]
        match = KERNEL_TROUBLE_PATTERN.search(window)
        if match:
            self._carry = ""
            raise ConsoleError(f"the guest kernel reported {match.group(0)!r}")

    def flush(self) -> None:
        if self.echo is not None:
            self.echo.flush()


class Console:
    """A running simulator, from its "sim>" prompt through guest shells."""

    def __init__(self, child: pexpect.spawn[str]) -> None:
        self._child = child
        # pexpect hands this each chunk of output it reads, during any expect.
        self._log = _ConsoleLog(child.logfile_read)
        child.logfile_read = self._log

    def _expect(
        self,
        pattern: str | re.Pattern[str] | Sequence[re.Pattern[str]],
        description: str,
        timeout: float,
    ) -> int:
        """Waits for pattern, or any of a list, and returns which matched."""
        try:
            if isinstance(pattern, str):
                return self._child.expect_exact(pattern, timeout=timeout)
            if isinstance(pattern, re.Pattern):
                return self._child.expect(pattern, timeout=timeout)
            return self._child.expect([*pattern], timeout=timeout)
        except (pexpect.TIMEOUT, pexpect.EOF) as error:
            raise ConsoleError(
                f"gave up waiting for {description!r} after {timeout} seconds "
                f"({type(error).__name__}); console showed: "
                f"{self._child.before!r}"
            ) from error

    def expect(self, text: str, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> None:
        self._expect(text, text, timeout)

    def send(self, text: str) -> None:
        self._child.send(text)

    def respond(
        self, prompt: str, reply: str, timeout: float = DEFAULT_TIMEOUT_SECONDS
    ) -> None:
        """Waits for prompt, then sends reply without adding a line ending."""
        self.expect(prompt, timeout)
        self.send(reply)

    def answer(
        self, prompt: str, reply: str, timeout: float = DEFAULT_TIMEOUT_SECONDS
    ) -> None:
        """Waits for prompt, then sends reply as a line."""
        self.respond(prompt, f"{reply}\r", timeout)

    def boot(self, device: str, program: str) -> None:
        self.answer(SIM_PROMPT, f"boot {device}")
        self.answer(BOOT_PROMPT, program)

    def boot_to_single_user(self, device: str, program: str = "") -> None:
        self.boot(device, program)
        self.expect(SHELL_PROMPT)

    def boot_to_multiuser(self) -> None:
        self.boot_to_single_user("rq0")
        self.continue_to_multiuser()

    def continue_to_multiuser(self) -> None:
        self.send(CONTROL_D)
        self.answer(LOGIN_PROMPT, "root", LONG_TIMEOUT_SECONDS)
        self.expect(SHELL_PROMPT)

    def _wait_for_status(self, command: str, timeout: float) -> int:
        self._expect(STATUS_PATTERN, command, timeout)
        return self._matched_status(command)

    def _matched_status(self, command: str) -> int:
        """Returns the status that STATUS_PATTERN just matched."""
        match = self._child.match
        if not isinstance(match, re.Match):
            raise ConsoleError(f"no exit status for {command!r}")
        status = int(match.group(1))
        self.expect(SHELL_PROMPT)
        return status

    def _raise_unless_zero(self, command: str, status: int) -> None:
        if status != 0:
            raise ConsoleError(
                f"{command!r} exited with status {status}; "
                f"console showed: {self._child.before!r}"
            )

    def shell(
        self,
        command: str,
        *,
        check: bool = True,
        replies: Sequence[tuple[str, str]] = (),
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> int:
        """Runs command at the guest shell and returns its exit status.

        Each entry of replies is a (prompt, line) answer the command needs.
        """
        self.send(f"{command}; {STATUS_COMMAND}\r")
        for prompt, reply in replies:
            self.answer(prompt, reply, timeout)
        status = self._wait_for_status(command, timeout)
        if check:
            self._raise_unless_zero(command, status)
        return status

    def _backup_once(self, path: str) -> None:
        self.shell(
            f'[ -e "{path}" -a ! -e "{path}.orig" ] && '
            f'cp -p "{path}" "{path}.orig" || :'
        )

    def _set_ownership(self, path: str, owner: str, group: str, mode: str) -> None:
        self.shell(f'chown {owner} "{path}"')
        self.shell(f'chgrp {group} "{path}"')
        self.shell(f'chmod {mode} "{path}"')

    def _send_lines(self, lines: Iterable[str], timeout: float) -> None:
        # Waiting for each echo paces the input and catches line editing
        # changing what was typed.
        for line in lines:
            self.send(f"{line}\r")
            self.expect(line, timeout)

    def write_file(
        self, path: str, data: bytes, owner: str, group: str, mode: str
    ) -> None:
        """Writes data to path on the guest and verifies its size."""
        self._backup_once(path)
        command = "uudecode"
        self.send(f"{command}; {STATUS_COMMAND}\r")
        self._send_lines(uuencode(data, path), DEFAULT_TIMEOUT_SECONDS)
        self._raise_unless_zero(
            command, self._wait_for_status(command, DEFAULT_TIMEOUT_SECONDS)
        )
        self.shell(f'test `wc -c < "{path}"` -eq {len(data)}')
        self._set_ownership(path, owner, group, mode)

    @contextlib.contextmanager
    def _quiet(self) -> Iterator[None]:
        """Stops echoing the guest's output, such as a file's encoding."""
        echo = self._log.echo
        self._log.echo = None
        try:
            yield
        finally:
            self._log.echo = echo

    def read_file(self, path: str) -> bytes:
        """Reads path from the guest and verifies its size and checksum."""
        command = f'uuencode "{path}" {UU_REMOTE_NAME}'
        self.send(f"{command}; {STATUS_COMMAND}\r")
        with self._quiet():
            matched = self._expect(
                [UU_BEGIN_PATTERN, STATUS_PATTERN], command, DEFAULT_TIMEOUT_SECONDS
            )
            if matched == READ_FAILED:
                output = self._child.before
                status = self._matched_status(command)
                raise ConsoleError(
                    f"{command!r} exited with status {status} before encoding; "
                    f"console showed: {output!r}"
                )
            self._expect(UU_END, command, LONG_TIMEOUT_SECONDS)
            data = uudecode(self._child.before or "")
        self._raise_unless_zero(
            command, self._wait_for_status(command, DEFAULT_TIMEOUT_SECONDS)
        )
        self.shell(f'test `wc -c < "{path}"` -eq {len(data)}')
        self.shell(f"test `sum \"{path}\" | awk '{{ print $1 }}'` -eq {bsd_sum(data)}")
        return data

    def copy_local_file(
        self, local_path: Path, path: str, owner: str, group: str, mode: str
    ) -> None:
        """Copies a file from the host to path on the guest."""
        self.write_file(path, local_path.read_bytes(), owner, group, mode)

    def set_clock(self) -> None:
        now = time.strftime("%y%m%d%H%M", time.gmtime())
        self.shell(f"date -n -u {now}")

    def halt(self, *, sync: bool = True) -> None:
        self.send("halt\r" if sync else "halt -n\r")
        self.expect(SIM_PROMPT)

    def interrupt(self) -> None:
        """Returns from the guest to the simulator's prompt."""
        self.send(CONTROL_E)
        self.expect(SIM_PROMPT)

    def quit(self) -> None:
        """Exits the simulator so it flushes and closes its disk."""
        self.send("quit\r")
        try:
            self._child.expect(pexpect.EOF, timeout=DEFAULT_TIMEOUT_SECONDS)
        except pexpect.TIMEOUT as error:
            raise ConsoleError("simulator did not exit") from error


@contextlib.contextmanager
def spawned(program: str, arguments: list[str]) -> Iterator[Console]:
    """Starts a program, echoing its output to stdout, and closes it on exit."""
    child = pexpect.spawn(
        program, arguments, encoding="ascii", codec_errors="backslashreplace"
    )
    child.logfile_read = sys.stdout
    try:
        yield Console(child)
    finally:
        child.close(force=True)


def simulator(
    program: str, tape: Path, disk: Path
) -> contextlib.AbstractContextManager[Console]:
    """Starts SIMH's pdp11, program, with tape and disk attached."""
    return spawned(program, [str(SIMH_CONFIG), str(tape), str(disk)])
