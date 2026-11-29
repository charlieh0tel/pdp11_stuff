"""Checks the default image's disk, then logs in: smoke SIMULATOR DISK PORT."""

import argparse
import sys
from pathlib import Path

from bsdbuild import config
from bsdbuild.console import (
    LOGIN_PROMPT,
    LONG_TIMEOUT_SECONDS,
    SHELL_PROMPT,
    Console,
    ConsoleError,
    spawned,
)

CONFIG = Path(__file__).parent.parent / "nat.ini"
TELNET_HOST = "127.0.0.1"
# fsck's scratch file for a file system too big for its tables in memory.
FSCK_SCRATCH = "/tmp/fsck"
# fsck's report, and the lines of it that fsck -n prints for a sound file
# system.  fsck -n exits 0 even after finding damage, so any other line fails.
FSCK_REPORT = "/tmp/fsck.out"
FSCK_UNEXPECTED = "/tmp/fsck.bad"
# Basic regular expressions, which sed in /bin, the root's, understands.
FSCK_SOUND_PATTERNS = (
    r"^$",
    r"^\*\* ",
    r"^File System: ",
    r"^[0-9]* files, [0-9]* used, [0-9]* free$",
    r"^Marking file system clean$",
)
MOUNTED = tuple(partition for partition in config.PARTITIONS if partition.mount)


def label_pattern(partition: config.Partition) -> str:
    """Returns the grep pattern for partition's line in disklabel's output."""
    return (
        f"^  {partition.letter}: *{partition.size} *{partition.start} "
        f"*{partition.fstype} "
    )


def sound_filter() -> str:
    """Returns sed's arguments to delete the report lines of a sound fsck."""
    return " ".join(f"-e '/{pattern}/d'" for pattern in FSCK_SOUND_PATTERNS)


def mount_pattern(partition: config.Partition) -> str:
    """Returns the grep pattern for partition's line in mount's output."""
    return f"^/dev/{partition.device} on {partition.mount}$"


def _check_label(console: Console) -> None:
    console.shell(f"disklabel {config.ROOT_DISK} | grep 'label: {config.LABEL}'")
    for partition in config.PARTITIONS:
        console.shell(
            f"disklabel {config.ROOT_DISK} | grep '{label_pattern(partition)}'"
        )


def _check_file_systems(console: Console) -> None:
    # In single-user, with only the root mounted, read-only checks.
    for partition in MOUNTED:
        console.shell(
            # -f checks a clean file system too; -t names the scratch file
            # rather than prompting for it only when one is needed.
            f"fsck -f -n -t {FSCK_SCRATCH} /dev/r{partition.device} "
            f"> {FSCK_REPORT} 2>&1; status=$?; cat {FSCK_REPORT}; "
            "test $status = 0",
            timeout=LONG_TIMEOUT_SECONDS,
        )
        console.shell(
            # && so that sed failing fails the check rather than passing it.
            f"sed {sound_filter()} {FSCK_REPORT} > {FSCK_UNEXPECTED} && "
            f"test ! -s {FSCK_UNEXPECTED}"
        )
    console.shell(f"rm -f {FSCK_SCRATCH} {FSCK_REPORT} {FSCK_UNEXPECTED}")


def _check_mounts(console: Console) -> None:
    for partition in MOUNTED:
        console.shell(f"mount | grep '{mount_pattern(partition)}'")


def run(simulator: str, disk: Path, port: int) -> None:
    with spawned(simulator, [str(CONFIG), str(disk), str(port)]) as console:
        console.boot_to_single_user("rq0")
        _check_label(console)
        _check_file_systems(console)
        console.continue_to_multiuser()
        with spawned("telnet", [TELNET_HOST, str(port)]) as remote:
            remote.answer(LOGIN_PROMPT, "root")
            remote.expect(SHELL_PROMPT)
            remote.shell(f"test `hostname` = {config.HOSTNAME}")
        _check_mounts(console)
        console.shell("sync")
        console.halt()
        console.quit()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("simulator")
    parser.add_argument("disk", type=Path)
    parser.add_argument("port", type=int)
    arguments = parser.parse_args()

    try:
        run(arguments.simulator, arguments.disk, arguments.port)
    except ConsoleError as error:
        print(f"smoke test failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
