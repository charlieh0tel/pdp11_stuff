"""Drives a simulated 2.11BSD machine through its console."""

from __future__ import annotations

import binascii
import contextlib
import os
import re
import sys
import tempfile
import time
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Protocol

import pexpect

# Not simh.ini, which Open SIMH runs at startup from the current directory.
SIMH_CONFIG = Path(__file__).parent.parent / "build.ini"
# What Open SIMH runs at startup, from $HOME, or else the current directory.
SIMH_STARTUP_FILE = "simh.ini"

SHELL_PROMPT = "# "
SIM_PROMPT = "sim> "
BOOT_PROMPT = ": "
# A /boot built with AUTOMULTIUSER counts down to the default kernel first;
# any key but Return stops it and gives BOOT_PROMPT.
AUTOBOOT_PROMPT = "Press <CR> to boot, or any other key to abort:"
AUTOBOOT_ABORT = " "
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

# What the guest kernel prints when it loses memory from a full resource map
# or panics.  Neither can come from uuencoded data, which has no lowercase.
KERNEL_TROUBLE_PATTERN = re.compile(
    r"(?:\w+: )?overflow, lost \d+ clicks[^\r\n]*|panic: [^\r\n]*"
)
# Output _ConsoleLog keeps from one chunk to the next, so that it finds a
# message split between chunks; longer than the messages' fixed text.
KERNEL_TROUBLE_CARRY = 80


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
        pattern: str | list[str] | re.Pattern[str],
        description: str,
        timeout: float,
    ) -> int:
        """Waits for pattern: text if a string, the earliest of several texts
        if a list, else a regular expression.  Returns the index of the text
        that matched, 0 for a single pattern."""
        try:
            if isinstance(pattern, re.Pattern):
                return self._child.expect(pattern, timeout=timeout)
            return self._child.expect_exact(pattern, timeout=timeout)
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

    def attach_disk(self, unit: str, sectors: int, disk: Path) -> None:
        """At the simulator's prompt, attaches disk as MSCP unit, such as rq1,
        sectors long."""
        for command in (
            f"set {unit} enabled",
            f"set -L {unit} rauser={sectors}",
            f"attach {unit} {disk}",
        ):
            self.answer(SIM_PROMPT, command)

    def boot(self, device: str, program: str) -> None:
        self.answer(SIM_PROMPT, f"boot {device}")
        # The countdown's own text holds BOOT_PROMPT, but starts first, so it
        # is the match when it comes.
        prompts = [AUTOBOOT_PROMPT, BOOT_PROMPT]
        description = " or ".join(prompts)
        if self._expect(prompts, description, DEFAULT_TIMEOUT_SECONDS) == 0:
            self.send(AUTOBOOT_ABORT)
            self.expect(BOOT_PROMPT)
        self.send(f"{program}\r")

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


def create_blank_disk(disk: Path, size: int) -> None:
    """Creates disk as a sparse file of size bytes, all zeros.

    SIMH would create a missing disk itself, but in full, and in its own
    format rather than raw.
    """
    disk.touch()
    os.truncate(disk, size)


@contextlib.contextmanager
def spawned(
    program: str, arguments: list[str], env: Mapping[str, str] | None = None
) -> Iterator[Console]:
    """Starts a program, echoing its output to stdout, and closes it on exit."""
    child = pexpect.spawn(
        program,
        arguments,
        env=None if env is None else dict(env),
        encoding="ascii",
        codec_errors="backslashreplace",
    )
    child.logfile_read = sys.stdout
    try:
        yield Console(child)
    finally:
        child.close(force=True)


@contextlib.contextmanager
def simh(program: str, config: Path, *arguments: str | Path) -> Iterator[Console]:
    """Starts SIMH's pdp11, program, running config with arguments, and with
    no startup file of the user's.

    Open SIMH has no switch to skip its startup file, so HOME is an empty
    directory but for an empty one, which also hides any in the current one.
    """
    with tempfile.TemporaryDirectory() as home:
        (Path(home) / SIMH_STARTUP_FILE).touch()
        with spawned(
            program,
            [str(config), *(str(argument) for argument in arguments)],
            {**os.environ, "HOME": home},
        ) as console:
            yield console


def simulator(
    program: str, tape: Path, disk: Path
) -> contextlib.AbstractContextManager[Console]:
    """Starts SIMH's pdp11, program, with build.ini, tape and disk."""
    return simh(program, SIMH_CONFIG, tape, disk)
