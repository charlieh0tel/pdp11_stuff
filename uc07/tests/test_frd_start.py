import io
import os
import select
import threading
from collections.abc import Iterator

import pytest

import frd_start
from frd_start import (
    FRD_START_ADDRESS,
    GO,
    IP_INIT,
    SA_FRD_READY,
    SA_STEPS,
    Odt,
    OdtError,
    Registers,
    configure_port,
    plan,
    start_frd,
)

FAST_TIMEOUT_SECONDS = 0.5
FAKE_POLL_SECONDS = 0.01
REGISTERS = Registers.from_csr(frd_start.DEFAULT_CSR)
FRD_BANNER = b"\r\nFRD MENU\r\n"
# SA before the IP write.
SA_AT_RESET = 0o0
# The fake's parity bit, for the eighth-bit test.
PARITY_BIT = 0x80


class FakeOdt:
    """A KDJ11 console ODT with a UC07 at REGISTERS, on a pty's master."""

    def __init__(
        self,
        fd: int,
        drop_echo_at: int | None = None,
        sa_busy_reads: int = 0,
        sa_after_ip: int = SA_STEPS[0][0],
        sa_at_end: int = SA_FRD_READY,
        no_device: bool = False,
        parity: bool = False,
    ) -> None:
        self.fd = fd
        # Index, among the typed characters, of the one not echoed.
        self.drop_echo_at = drop_echo_at
        # SA reads after each deposit that still give the old reading.
        self.sa_busy_reads = sa_busy_reads
        # What SA comes to after the IP write and after the last deposit.
        self.sa_after_ip = sa_after_ip
        self.sa_at_end = sa_at_end
        self.no_device = no_device
        self.parity = parity
        # Every byte typed, in order.
        self.typed = bytearray()
        # Address and value of each deposit, in order.
        self.deposits: list[tuple[int, int]] = []
        self.started_at: int | None = None
        self.sa = SA_AT_RESET
        # What SA comes to once the busy reads are over, if it is changing.
        self._sa_next: int | None = None
        self._busy_reads_left = 0
        self._digits = ""
        self._open: int | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run)

    def __enter__(self) -> "FakeOdt":
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._stop.set()
        self._thread.join()

    def _send(self, data: bytes) -> None:
        if self.parity:
            data = bytes(byte | PARITY_BIT for byte in data)
        os.write(self.fd, data)

    def _run(self) -> None:
        while not self._stop.is_set():
            ready, _, _ = select.select([self.fd], [], [], FAKE_POLL_SECONDS)
            if ready:
                for byte in os.read(self.fd, 1024):
                    self._receive(chr(byte))

    def _read_sa(self) -> int:
        if self._sa_next is not None:
            if self._busy_reads_left:
                self._busy_reads_left -= 1
            else:
                self.sa, self._sa_next = self._sa_next, None
        return self.sa

    def _change_sa(self, value: int) -> None:
        self._sa_next, self._busy_reads_left = value, self.sa_busy_reads

    def _write(self, address: int, value: int) -> None:
        self.deposits.append((address, value))
        if address == REGISTERS.ip:
            self._change_sa(self.sa_after_ip)
        elif (self.sa, value) == SA_STEPS[0]:
            self._change_sa(SA_STEPS[1][0])
        elif (self.sa, value) == SA_STEPS[1]:
            self._change_sa(self.sa_at_end)

    def _receive(self, char: str) -> None:
        index = len(self.typed)
        self.typed += char.encode()
        if char == "\r":
            if self._open is not None and self._digits:
                self._write(self._open, int(self._digits, 8))
            self._open, self._digits = None, ""
            self._send(b"\r\n@")
            return
        if index != self.drop_echo_at:
            self._send(char.encode())
        if char == "/":
            address = int(self._digits, 8)
            if self.no_device:
                self._send(b"?\r\n@")
                self._digits = ""
                return
            contents = self._read_sa() if address == REGISTERS.sa else 0
            self._send(f"{contents:06o} ".encode())
            self._open, self._digits = address, ""
        elif char == "G":
            self.started_at = int(self._digits, 8)
            self._send(FRD_BANNER)
        else:
            self._digits += char


@pytest.fixture
def pty() -> Iterator[tuple[int, int]]:
    """A pty's master and its raw slave, closed afterward."""
    master, slave = os.openpty()
    configure_port(slave, frd_start.DEFAULT_BAUD)
    yield master, slave
    os.close(master)
    os.close(slave)


@pytest.fixture(autouse=True)
def no_pauses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(frd_start, "PAUSE_SECONDS", 0.0)
    monkeypatch.setattr(frd_start, "SA_POLL_INTERVAL_SECONDS", 0.0)


def test_registers_from_the_default_csr() -> None:
    assert REGISTERS == Registers(0o17772150, 0o17772152)


def test_registers_from_another_csr() -> None:
    assert Registers.from_csr(0o160334) == Registers(0o17760334, 0o17760336)


@pytest.mark.parametrize("csr", [0o157776, 0o172151, 0o200000])
def test_registers_reject_a_bad_csr(csr: int) -> None:
    with pytest.raises(ValueError):
        Registers.from_csr(csr)


def test_plan_is_the_bootstrap() -> None:
    assert plan(REGISTERS) == [
        "17772150/1",
        "17772152/30003    (after SA reads 005400)",
        "17772152/42000    (after SA reads 000400)",
        "17772152/    (until SA reads 002000)",
        "200G",
    ]


def test_dry_run_opens_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    assert frd_start.main(["/nonexistent", "--dry-run", "--csr", "160334"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "17760334/1"


def test_start_frd_types_the_bootstrap(pty: tuple[int, int]) -> None:
    master, slave = pty
    log = io.StringIO()
    with FakeOdt(master, sa_busy_reads=2) as fake:
        start_frd(Odt(slave, slave, log, FAST_TIMEOUT_SECONDS), REGISTERS)
        out = io.BytesIO()
        Odt(slave, slave, log, FAST_TIMEOUT_SECONDS).copy_output(
            FAST_TIMEOUT_SECONDS, out
        )
    assert fake.deposits == [
        (REGISTERS.ip, IP_INIT),
        (REGISTERS.sa, SA_STEPS[0][1]),
        (REGISTERS.sa, SA_STEPS[1][1]),
    ]
    assert fake.started_at == FRD_START_ADDRESS
    assert out.getvalue() == GO.encode() + FRD_BANNER
    lines = log.getvalue().splitlines()
    assert lines == [
        "17772150/000000 1",
        "17772152/000000",
        "17772152/000000",
        "17772152/005400",
        "17772152/005400 30003",
        "17772152/005400",
        "17772152/005400",
        "17772152/000400",
        "17772152/000400 42000",
        "17772152/000400",
        "17772152/000400",
        "17772152/002000",
        "200G",
    ]


def test_eighth_bit_is_ignored(pty: tuple[int, int]) -> None:
    master, slave = pty
    with FakeOdt(master, parity=True) as fake:
        start_frd(Odt(slave, slave, io.StringIO(), FAST_TIMEOUT_SECONDS), REGISTERS)
    assert fake.started_at == FRD_START_ADDRESS


def test_dropped_echo_names_the_character(pty: tuple[int, int]) -> None:
    master, slave = pty
    # The wake CR is typed first; then "17772150/", so index 4 is a "7".
    with FakeOdt(master, drop_echo_at=4) as fake:
        with pytest.raises(OdtError, match="typed '7'; ODT echoed nothing"):
            start_frd(Odt(slave, slave, io.StringIO(), FAST_TIMEOUT_SECONDS), REGISTERS)
    assert fake.deposits == []


def test_unexpected_sa_times_out_before_depositing(
    pty: tuple[int, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    master, slave = pty
    monkeypatch.setattr(frd_start, "SA_TIMEOUT_SECONDS", 0.1)
    with FakeOdt(master, sa_after_ip=0o1234) as fake:
        with pytest.raises(OdtError, match="SA reads 001234, not 005400"):
            start_frd(Odt(slave, slave, io.StringIO(), FAST_TIMEOUT_SECONDS), REGISTERS)
    assert fake.deposits == [(REGISTERS.ip, IP_INIT)]


def test_sa_never_ready_times_out(
    pty: tuple[int, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    master, slave = pty
    monkeypatch.setattr(frd_start, "SA_TIMEOUT_SECONDS", 0.1)
    with FakeOdt(master, sa_at_end=SA_STEPS[1][0]) as fake:
        with pytest.raises(OdtError, match="SA reads 000400, not 002000"):
            start_frd(Odt(slave, slave, io.StringIO(), FAST_TIMEOUT_SECONDS), REGISTERS)
    assert fake.started_at is None


def test_no_device_raises(pty: tuple[int, int]) -> None:
    master, slave = pty
    with FakeOdt(master, no_device=True):
        with pytest.raises(OdtError, match="answered '\\?'"):
            start_frd(Odt(slave, slave, io.StringIO(), FAST_TIMEOUT_SECONDS), REGISTERS)


def test_silent_port_has_no_prompt(pty: tuple[int, int]) -> None:
    _, slave = pty
    with pytest.raises(OdtError, match="no ODT prompt"):
        Odt(slave, slave, io.StringIO(), FAST_TIMEOUT_SECONDS).wake()


def test_main_starts_the_frd(
    pty: tuple[int, int], capfd: pytest.CaptureFixture[str]
) -> None:
    master, slave = pty
    with FakeOdt(master) as fake:
        status = frd_start.main([os.ttyname(slave), "--watch", "0.3"])
    assert status == 0
    assert fake.started_at == FRD_START_ADDRESS
    assert capfd.readouterr().out == GO + FRD_BANNER.decode()


def test_main_reports_an_error(
    pty: tuple[int, int], capfd: pytest.CaptureFixture[str]
) -> None:
    _, slave = pty
    path = os.ttyname(slave)
    assert frd_start.main([path]) == 1
    assert capfd.readouterr().err.startswith(f"{path}: no ODT prompt")


def test_stdio_starts_the_frd_without_watching(
    pty: tuple[int, int],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    master, slave = pty
    monkeypatch.setattr(frd_start, "STDIN_FD", slave)
    monkeypatch.setattr(frd_start, "STDOUT_FD", slave)
    with FakeOdt(master) as fake:
        status = frd_start.main(["--stdio"])
    assert status == 0
    assert fake.started_at == FRD_START_ADDRESS
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("argv", [[], ["/dev/null", "--stdio"]])
def test_device_or_stdio_but_not_both(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        frd_start.main(argv)
    assert exit_info.value.code == 2
