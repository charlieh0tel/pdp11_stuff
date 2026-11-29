import binascii
import re
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import Mock

import pexpect
import pytest

from bsdbuild.console import (
    STATUS_COMMAND,
    STATUS_PATTERN,
    UU_LINE_BYTES,
    Console,
    ConsoleError,
    _ConsoleLog,
    bsd_sum,
    uudecode,
    uuencode,
)

FAST_TIMEOUT_SECONDS = 0.5
TEST_TIMEOUT_SECONDS = 10.0


@pytest.fixture
def console() -> Iterator[Console]:
    """A Console attached to a host shell that prompts like the guest."""
    child = pexpect.spawn(
        "/bin/sh",
        ["-i"],
        encoding="ascii",
        codec_errors="backslashreplace",
        env={"PS1": "# ", "PATH": "/usr/bin:/bin"},
    )
    test_console = Console(child)
    test_console.expect("# ", TEST_TIMEOUT_SECONDS)
    yield test_console
    child.close(force=True)


def _decode(lines: list[str]) -> bytes:
    return b"".join(binascii.a2b_uu(line + "\n") for line in lines[1:-2])


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"x",
        b"\x00" * 3,
        b"a" * (UU_LINE_BYTES - 1),
        b"a" * UU_LINE_BYTES,
        b"a" * (UU_LINE_BYTES + 1),
        bytes(range(256)),
    ],
)
def test_uuencode_round_trips(data: bytes) -> None:
    assert _decode(uuencode(data, "/etc/f")) == data


def test_uuencode_frame() -> None:
    lines = uuencode(b"x", "/etc/f")
    assert lines[0] == "begin 644 /etc/f"
    assert lines[-2:] == ["`", "end"]


def test_uuencode_never_ends_a_line_with_space() -> None:
    assert not any(line.endswith(" ") for line in uuencode(b"\x00" * 90, "f"))


@pytest.mark.parametrize(
    "data", [b"", b"x", b"a" * UU_LINE_BYTES, bytes(range(256)) * 3]
)
def test_uudecode_reverses_uuencode(data: bytes) -> None:
    body = "\r\n".join(uuencode(data, "f")[1:-1])
    assert uudecode(body) == data


def test_uudecode_ignores_padding_after_a_short_line() -> None:
    # 2.11BSD's uuencode pads to a whole group with leftover bytes: "K" is 43
    # bytes, which need 58 characters, but the line has 60.
    line = binascii.b2a_uu(b"a" * 45).decode("ascii").rstrip("\n")
    assert uudecode("K" + line[1:]) == b"a" * 43


def test_uudecode_accepts_spaces_for_zeros() -> None:
    # Old uuencodes write a space where newer ones write a backtick.
    assert uudecode("#    \n") == b"\x00" * 3


# Checksums from coreutils' "sum -r", which uses the same algorithm.
@pytest.mark.parametrize(
    ("data", "checksum"),
    [(b"", 0), (b"a", 97), (b"abc", 16556), (bytes(range(256)) * 4, 2048)],
)
def test_bsd_sum_matches_sum(data: bytes, checksum: int) -> None:
    assert bsd_sum(data) == checksum


@pytest.mark.parametrize(("sync", "command"), [(True, "halt\r"), (False, "halt -n\r")])
def test_halt_syncs_only_when_asked(sync: bool, command: str) -> None:
    child = Mock()
    Console(child).halt(sync=sync)
    child.send.assert_called_once_with(command)


def test_status_pattern_ignores_the_typed_command() -> None:
    assert STATUS_PATTERN.search(STATUS_COMMAND) is None


def test_shell_returns_zero(console: Console) -> None:
    assert console.shell("true", timeout=TEST_TIMEOUT_SECONDS) == 0


def test_shell_raises_on_failure(console: Console) -> None:
    with pytest.raises(ConsoleError, match="status 1"):
        console.shell("false", timeout=TEST_TIMEOUT_SECONDS)


def test_status_ten_is_not_zero(console: Console) -> None:
    with pytest.raises(ConsoleError, match="status 10"):
        console.shell("sh -c 'exit 10'", timeout=TEST_TIMEOUT_SECONDS)


def test_shell_can_ignore_failure(console: Console) -> None:
    assert console.shell("false", check=False, timeout=TEST_TIMEOUT_SECONDS) == 1


def test_shell_times_out_instead_of_hanging(console: Console) -> None:
    with pytest.raises(ConsoleError, match=re.escape("sleep 5")):
        console.shell("sleep 5", timeout=FAST_TIMEOUT_SECONDS)


@pytest.mark.parametrize(
    ("first", "second"),
    [("coremap: over", "flow, lost 44 clicks at 012605"), ("pa", "nic: swsiz")],
)
def test_kernel_trouble_raises_at_once(
    console: Console, first: str, second: str
) -> None:
    # Split inside the trigger phrase, so that only the output matches, not the
    # shell's echo of the command.
    message = first + second
    with pytest.raises(ConsoleError, match=re.escape(repr(message))):
        console.shell(
            f"echo '{first}''{second}'; sleep 5", timeout=TEST_TIMEOUT_SECONDS
        )


def test_kernel_trouble_split_between_chunks_raises() -> None:
    log = _ConsoleLog(None)
    log.write("text\r\ncoremap: overflow, lo")
    with pytest.raises(ConsoleError, match="coremap: overflow, lost 6 clicks"):
        log.write("st 6 clicks at 010745\r\n")


def test_quiet_still_scans_for_kernel_trouble(console: Console) -> None:
    with console._quiet(), pytest.raises(ConsoleError, match="panic: swsiz"):
        console.shell("echo 'pa''nic: swsiz'; sleep 5", timeout=TEST_TIMEOUT_SECONDS)


def test_read_file_returns_the_file(console: Console, tmp_path: Path) -> None:
    data = bytes(range(256)) * 2
    path = tmp_path / "data"
    path.write_bytes(data)
    assert console.read_file(str(path)) == data


def test_read_file_raises_on_a_missing_file(console: Console, tmp_path: Path) -> None:
    with pytest.raises(ConsoleError):
        console.read_file(str(tmp_path / "missing"))


def test_shell_answers_prompts(console: Console) -> None:
    command = "printf 'NAME: '; read answer; test \"$answer\" = reply"
    status = console.shell(
        command, replies=[("NAME: ", "reply")], timeout=TEST_TIMEOUT_SECONDS
    )
    assert status == 0
