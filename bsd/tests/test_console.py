import binascii
import re
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import Mock

import pexpect
import pytest

from bsdbuild.console import (
    AUTOBOOT_ABORT,
    STATUS_COMMAND,
    STATUS_PATTERN,
    UU_LINE_BYTES,
    Console,
    ConsoleError,
    _ConsoleLog,
    simh,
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


def test_shell_answers_prompts(console: Console) -> None:
    command = "printf 'NAME: '; read answer; test \"$answer\" = reply"
    status = console.shell(
        command, replies=[("NAME: ", "reply")], timeout=TEST_TIMEOUT_SECONDS
    )
    assert status == 0


def test_simh_gives_an_empty_startup_file_and_the_arguments(tmp_path: Path) -> None:
    # /bin/sh stands in for SIMH: it runs the config as a script.
    config = tmp_path / "config"
    config.write_text(
        'test -f "$HOME/simh.ini" && test ! -s "$HOME/simh.ini" '
        '&& echo "HOME=$HOME ARGUMENTS=$*."\n'
    )
    with simh("/bin/sh", config, tmp_path / "disk", "2323") as console:
        console.expect(f"ARGUMENTS={tmp_path / 'disk'} 2323.", TEST_TIMEOUT_SECONDS)
        before = console._child.before or ""
        home = Path(before.rsplit("HOME=", 1)[1].strip())
    assert home != Path.home()
    assert not home.exists()


# Stands in for SIMH and /boot: takes the boot command, optionally counts down
# and reads one key, then asks for a program and reports what it was given.
_FAKE_BOOT = r"""
printf 'sim> '; read command
printf '\r\n83Boot from ra(0,0,0) at 0172150\r\n'
key=none
if test "$1" = countdown; then
    printf 'Press <CR> to boot, or any other key to abort:  \b5'
    stty -icanon min 1
    key=$(dd bs=1 count=1 2>/dev/null)
    stty icanon
    printf '\r\n'
fi
printf ': '; read program
echo "GOT command=[$command] key=[$key] program=[$program]."
"""


@pytest.mark.parametrize(
    ("mode", "key"), [("countdown", AUTOBOOT_ABORT), ("prompt", "none")]
)
def test_boot_stops_any_countdown_and_names_the_program(mode: str, key: str) -> None:
    child = pexpect.spawn(
        "/bin/sh",
        ["-c", _FAKE_BOOT, "fake-boot", mode],
        encoding="ascii",
        env={"PATH": "/usr/bin:/bin"},
    )
    try:
        console = Console(child)
        console.boot("rq0", "unix")
        console.expect(
            f"GOT command=[boot rq0] key=[{key}] program=[unix].",
            TEST_TIMEOUT_SECONDS,
        )
    finally:
        child.close(force=True)
