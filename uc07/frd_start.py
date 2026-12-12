"""Starts the Emulex UC07's firmware-resident diagnostics (FRD) through the
console ODT of a halted PDP-11, typing one character at a time and waiting
for each echo.

The sequence is that of the UC07 manual (UC0751001-F, section 5.4.2), with
CR and the address retyped in place of LF and "/".
"""

from __future__ import annotations

import argparse
import os
import select
import sys
import termios
import time
import tty
from collections.abc import Sequence
from dataclasses import dataclass
from typing import BinaryIO, TextIO

DEFAULT_BAUD = 9600
# The standard MSCP CSR, a 16-bit I/O page address, in octal.
DEFAULT_CSR = 0o172150
# The I/O page: its 16-bit base and the 22-bit address ODT uses for it.
IO_PAGE_BASE = 0o160000
IO_PAGE_BASE_22 = 0o17760000
# SA is the word after IP.
SA_OFFSET = 2

# Written to IP to initialize the controller.
IP_INIT = 0o1
# The two SA deposits, each with the SA reading that must precede it.
SA_STEPS = ((0o5400, 0o30003), (0o400, 0o42000))
# SA once the FRD is loaded.
SA_FRD_READY = 0o2000
# Where the FRD starts in host memory.
FRD_START_ADDRESS = 0o200

# Wait after the last SA deposit before polling SA for SA_FRD_READY.
PAUSE_SECONDS = 1.0
SA_POLL_INTERVAL_SECONDS = 0.25
# How long SA may take to reach each expected reading.
SA_TIMEOUT_SECONDS = 10.0
# Wait for each echo and each ODT reply.
REPLY_TIMEOUT_SECONDS = 2.0
# How long to copy the FRD's output after starting it.
DEFAULT_WATCH_SECONDS = 5.0

ODT_PROMPT = b"@"
ODT_ERROR = b"?"
CR = b"\r"
LINE_ENDS = b"\r\n"
OPEN = "/"
GO = "G"
# The port under --stdio: minicom's IO-Red attaches it to these.
STDIN_FD = 0
STDOUT_FD = 1
# ODT sends 7-bit ASCII; the eighth bit may be parity or mark.
ASCII_MASK = 0x7F


class OdtError(RuntimeError):
    """ODT dropped a character, answered unexpectedly or stopped answering."""


@dataclass(frozen=True)
class Registers:
    """The UC07's IP and SA registers, as 22-bit ODT addresses."""

    ip: int
    sa: int

    @classmethod
    def from_csr(cls, csr: int) -> Registers:
        """Returns the registers at csr, a 16-bit I/O page address."""
        if not IO_PAGE_BASE <= csr < 1 << 16 or csr % 2:
            raise ValueError(f"CSR {csr:o} is not an even I/O page address")
        ip = IO_PAGE_BASE_22 + csr - IO_PAGE_BASE
        return cls(ip, ip + SA_OFFSET)


def plan(registers: Registers) -> list[str]:
    """Returns the ODT lines the bootstrap types, for --dry-run."""
    ip, sa = f"{registers.ip:o}", f"{registers.sa:o}"
    lines = [f"{ip}/{IP_INIT:o}"]
    lines += [
        f"{sa}/{value:o}    (after SA reads {expected:06o})"
        for expected, value in SA_STEPS
    ]
    lines.append(f"{sa}/    (until SA reads {SA_FRD_READY:06o})")
    lines.append(f"{FRD_START_ADDRESS:o}{GO}")
    return lines


def configure_port(fd: int, baud: int) -> None:
    """Sets fd raw, 8N1, at baud, with no flow control or hangup on close."""
    try:
        speed = getattr(termios, f"B{baud}")
    except AttributeError:
        raise ValueError(f"unsupported baud rate {baud}") from None
    tty.setraw(fd)
    attributes = termios.tcgetattr(fd)
    attributes[0] &= ~(termios.IXON | termios.IXOFF | termios.IXANY)
    attributes[2] &= ~(termios.CSIZE | termios.PARENB | termios.CSTOPB)
    attributes[2] &= ~(termios.CRTSCTS | termios.HUPCL)
    attributes[2] |= termios.CS8 | termios.CLOCAL | termios.CREAD
    attributes[4] = attributes[5] = speed
    termios.tcsetattr(fd, termios.TCSANOW, attributes)
    termios.tcflush(fd, termios.TCIOFLUSH)


class Odt:
    """The console ODT of a halted PDP-11, read from read_fd and written to
    write_fd, which may be the same serial port."""

    def __init__(
        self,
        read_fd: int,
        write_fd: int,
        log: TextIO,
        timeout: float = REPLY_TIMEOUT_SECONDS,
    ) -> None:
        self._read_fd = read_fd
        self._write_fd = write_fd
        self._log = log
        self._timeout = timeout

    def _read_byte(self, deadline: float) -> bytes:
        """Returns the next byte, masked to ASCII, or b"" at the deadline."""
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return b""
        ready, _, _ = select.select([self._read_fd], [], [], remaining)
        if not ready:
            return b""
        data = os.read(self._read_fd, 1)
        if not data:
            raise OdtError("the serial port closed")
        return bytes([data[0] & ASCII_MASK])

    def _type(self, char: str) -> None:
        """Sends char and waits for its echo."""
        os.write(self._write_fd, char.encode("ascii"))
        echo = self._read_byte(time.monotonic() + self._timeout)
        if echo != char.encode("ascii"):
            received = repr(echo) if echo else "nothing"
            raise OdtError(f"typed {char!r}; ODT echoed {received}")

    def _read_until(self, end: bytes, what: str) -> bytes:
        """Returns ODT's output up to and including end."""
        deadline = time.monotonic() + self._timeout
        received = b""
        while not received.endswith(end):
            byte = self._read_byte(deadline)
            if not byte:
                raise OdtError(f"no {what}; received {received!r}")
            received += byte
            if byte == ODT_ERROR:
                raise OdtError(f"ODT answered '?' waiting for {what}")
        return received

    def _prompt(self) -> None:
        """Ends the line with CR and waits for the prompt."""
        os.write(self._write_fd, CR)
        received = self._read_until(ODT_PROMPT, "prompt")
        if received.strip(LINE_ENDS) != ODT_PROMPT:
            raise OdtError(f"expected the prompt; received {received!r}")

    def wake(self) -> None:
        """Types CR and waits for a prompt, ignoring what comes before it."""
        os.write(self._write_fd, CR)
        deadline = time.monotonic() + self._timeout
        received = b""
        while not received.endswith(ODT_PROMPT):
            byte = self._read_byte(deadline)
            if not byte:
                raise OdtError(f"no ODT prompt; received {received!r}")
            received += byte

    def _open(self, address: int) -> int:
        """Types "address/" and returns the contents ODT prints."""
        for char in f"{address:o}{OPEN}":
            self._type(char)
        what = f"contents of {address:o}"
        received = self._read_until(b" ", what)
        # Skip any spaces before the contents.
        while not received.strip():
            received += self._read_until(b" ", what)
        contents = received.strip()
        try:
            return int(contents, 8)
        except ValueError:
            raise OdtError(
                f"{address:o} has contents {received!r}, not an octal word"
            ) from None

    def examine(self, address: int) -> int:
        """Returns the contents of address, leaving it unchanged."""
        contents = self._open(address)
        self._prompt()
        print(f"{address:o}/{contents:06o}", file=self._log)
        return contents

    def deposit(self, address: int, value: int, expected: int | None = None) -> None:
        """Deposits value at address; if expected is given, first checks that
        address holds it."""
        contents = self._open(address)
        if expected is not None and contents != expected:
            self._prompt()
            raise OdtError(f"{address:o} reads {contents:06o}, not {expected:06o}")
        for char in f"{value:o}":
            self._type(char)
        self._prompt()
        print(f"{address:o}/{contents:06o} {value:o}", file=self._log)

    def go(self, address: int) -> None:
        """Starts the CPU at address.  Does not wait for the G's echo."""
        for char in f"{address:o}":
            self._type(char)
        os.write(self._write_fd, GO.encode("ascii"))
        print(f"{address:o}{GO}", file=self._log)

    def copy_output(self, seconds: float, out: BinaryIO) -> None:
        """Copies what arrives in the next seconds to out."""
        deadline = time.monotonic() + seconds
        while byte := self._read_byte(deadline):
            out.write(byte)
            out.flush()


def wait_for_sa(odt: Odt, registers: Registers, expected: int) -> None:
    """Polls SA until it reads expected; any other reading only means the
    UC07 has not got there yet, so only the timeout fails."""
    deadline = time.monotonic() + SA_TIMEOUT_SECONDS
    while (contents := odt.examine(registers.sa)) != expected:
        if time.monotonic() >= deadline:
            raise OdtError(
                f"SA reads {contents:06o}, not {expected:06o},"
                f" after {SA_TIMEOUT_SECONDS:g} s"
            )
        time.sleep(SA_POLL_INTERVAL_SECONDS)


def start_frd(odt: Odt, registers: Registers) -> None:
    """Types the bootstrap and starts the FRD."""
    odt.wake()
    odt.deposit(registers.ip, IP_INIT)
    for expected, value in SA_STEPS:
        wait_for_sa(odt, registers, expected)
        odt.deposit(registers.sa, value, expected)
    time.sleep(PAUSE_SECONDS)
    wait_for_sa(odt, registers, SA_FRD_READY)
    odt.go(FRD_START_ADDRESS)


def _octal(text: str) -> int:
    return int(text, 8)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device", nargs="?", help="serial port, such as /dev/ttyUSB0")
    parser.add_argument(
        "--stdio",
        action="store_true",
        help="use stdin and stdout as the port, as a minicom protocol"
        " with IO-Red; leaves the port's settings alone and does not watch",
    )
    parser.add_argument("--baud", type=int, default=DEFAULT_BAUD)
    parser.add_argument(
        "--csr",
        type=_octal,
        default=DEFAULT_CSR,
        help=f"the UC07's 16-bit CSR, in octal (default {DEFAULT_CSR:o})",
    )
    parser.add_argument(
        "--watch",
        type=float,
        default=DEFAULT_WATCH_SECONDS,
        help="seconds to show the FRD's output (default %(default)g)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="print the ODT lines and exit"
    )
    arguments = parser.parse_args(argv)
    if arguments.stdio == (arguments.device is not None):
        parser.error("give a device or --stdio, not both or neither")
    try:
        registers = Registers.from_csr(arguments.csr)
    except ValueError as error:
        parser.error(str(error))
    if arguments.dry_run:
        print("\n".join(plan(registers)))
        return 0
    if arguments.stdio:
        try:
            start_frd(Odt(STDIN_FD, STDOUT_FD, sys.stderr), registers)
        except (OdtError, OSError) as error:
            print(f"stdio: {error}", file=sys.stderr)
            return 1
        return 0
    try:
        fd = os.open(arguments.device, os.O_RDWR | os.O_NOCTTY)
    except OSError as error:
        print(f"{arguments.device}: {error.strerror}", file=sys.stderr)
        return 1
    try:
        configure_port(fd, arguments.baud)
        odt = Odt(fd, fd, sys.stderr)
        start_frd(odt, registers)
        odt.copy_output(arguments.watch, sys.stdout.buffer)
    except (ValueError, OdtError, OSError) as error:
        print(f"{arguments.device}: {error}", file=sys.stderr)
        return 1
    finally:
        os.close(fd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
