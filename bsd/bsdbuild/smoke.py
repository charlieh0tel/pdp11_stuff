"""Checks the default image's disk, then logs in: smoke SIMULATOR DISK PORT.

With --machine NAME --home HOME, checks that machine's system disk, DISK, and
home disk, HOME, instead, on the site LAN.
"""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from bsdbuild import config, customize, machine
from bsdbuild.console import (
    LOGIN_PROMPT,
    LONG_TIMEOUT_SECONDS,
    SHELL_PROMPT,
    Console,
    ConsoleError,
    simh,
    spawned,
)

CONFIG = Path(__file__).parent.parent / "nat.ini"
SITE_CONFIG = Path(__file__).parent.parent / "site.ini"
# Both disks of a site machine, in label order.
SITE_PARTITIONS = config.SITE_PARTITIONS + config.SITE_HOME_PARTITIONS
TELNET_HOST = "127.0.0.1"
PASSWORD_PROMPT = "Password:"
# What telnet passes as TERM: one the user's .login runs tset on without
# asking for a terminal type.
TELNET_TERM = "vt100"
# Marks the user's login check, so that the typed command, whose backquotes
# keep it from matching, is not taken for the answer.
USER_CHECK = "LOGGEDIN"
# What fsck -p, run as /etc/rc runs it, with no file system named and with a
# scratch file, says of each one in /etc/fstab that it skips for its clean
# flag.  fsck finds that it needs the scratch file before it reads the flag.
FSCK_CLEAN = "file system is clean; not checking"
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


def label_pattern(partition: config.Partition) -> str:
    """Returns the grep pattern for partition's line in disklabel's output."""
    return (
        f"^  {partition.letter}: *{partition.size} *{partition.start} "
        f"*{partition.fstype} "
    )


def clean_pattern(partition: config.Partition) -> str:
    """Returns the grep pattern for fsck -p's line skipping partition as
    clean; it names the root by its block device and the rest by raw."""
    return f"^/dev/r*{partition.device}: {FSCK_CLEAN}$"


def sound_filter() -> str:
    """Returns sed's arguments to delete the report lines of a sound fsck."""
    return " ".join(f"-e '/{pattern}/d'" for pattern in FSCK_SOUND_PATTERNS)


def mount_pattern(partition: config.Partition) -> str:
    """Returns the grep pattern for partition's line in mount's output."""
    return f"^/dev/{partition.device} on {partition.mount}$"


def mounted(partitions: Sequence[config.Partition]) -> list[config.Partition]:
    """Returns the partitions that /etc/fstab mounts."""
    return [partition for partition in partitions if partition.mount]


def _check_label(
    console: Console, disk: str, label: str, partitions: Sequence[config.Partition]
) -> None:
    console.shell(f"disklabel {disk} | grep 'label: {label}'")
    for partition in partitions:
        console.shell(f"disklabel {disk} | grep '{label_pattern(partition)}'")


def _check_file_systems(
    console: Console, partitions: Sequence[config.Partition]
) -> None:
    # Before anything writes to them: each must be clean, or each boot checks
    # it in full.
    console.shell(
        f"fsck -p -t {config.FSCK_SCRATCH} > {FSCK_REPORT} 2>&1; cat {FSCK_REPORT}"
    )
    for partition in mounted(partitions):
        console.shell(f"grep '{clean_pattern(partition)}' {FSCK_REPORT}")
    # In single-user, with only the root mounted, read-only checks.
    for partition in mounted(partitions):
        console.shell(
            # -f checks a clean file system too; -t names the scratch file
            # rather than prompting for it only when one is needed.
            f"fsck -f -n -t {config.FSCK_SCRATCH} /dev/r{partition.device} "
            f"> {FSCK_REPORT} 2>&1; status=$?; cat {FSCK_REPORT}; "
            "test $status = 0",
            timeout=LONG_TIMEOUT_SECONDS,
        )
        console.shell(
            # && so that sed failing fails the check rather than passing it.
            f"sed {sound_filter()} {FSCK_REPORT} > {FSCK_UNEXPECTED} && "
            f"test ! -s {FSCK_UNEXPECTED}"
        )
    console.shell(f"rm -f {config.FSCK_SCRATCH} {FSCK_REPORT} {FSCK_UNEXPECTED}")


def _check_mounts(console: Console, partitions: Sequence[config.Partition]) -> None:
    for partition in mounted(partitions):
        console.shell(f"mount | grep '{mount_pattern(partition)}'")


def _check_user_login(port: int) -> None:
    """Logs in over telnet as the site user, with the password, and checks
    who and where the shell is."""
    env = dict(os.environ, TERM=TELNET_TERM)
    with spawned("telnet", [TELNET_HOST, str(port)], env) as remote:
        remote.answer(LOGIN_PROMPT, customize.USER_NAME)
        remote.answer(PASSWORD_PROMPT, customize.USER_PASSWORD)
        remote.send(f"echo {USER_CHECK}=`whoami`:`pwd`\r")
        remote.expect(f"{USER_CHECK}={customize.USER_NAME}:{customize.USER_HOME}")


def run(simulator: str, disk: Path, port: int) -> None:
    with simh(simulator, CONFIG, disk, str(port)) as console:
        console.boot_to_single_user("rq0")
        _check_label(console, config.ROOT_DISK, config.LABEL, config.PARTITIONS)
        _check_file_systems(console, config.PARTITIONS)
        console.continue_to_multiuser()
        with spawned("telnet", [TELNET_HOST, str(port)]) as remote:
            remote.answer(LOGIN_PROMPT, "root")
            remote.expect(SHELL_PROMPT)
            remote.shell(f"test `hostname` = {config.HOSTNAME}")
        _check_mounts(console, config.PARTITIONS)
        console.shell("sync")
        console.halt()
        console.quit()


def run_site(simulator: str, disk: Path, home: Path, port: int, name: str) -> None:
    address = machine.host_addresses(machine.HOSTS_FILE.read_text())[name]
    with simh(simulator, SITE_CONFIG, disk, str(port), address, home) as console:
        console.boot_to_single_user("rq0")
        _check_label(console, config.ROOT_DISK, customize.LABEL, config.SITE_PARTITIONS)
        _check_label(
            console,
            config.HOME_DISK,
            customize.HOME_LABEL,
            config.SITE_HOME_PARTITIONS,
        )
        _check_file_systems(console, SITE_PARTITIONS)
        console.continue_to_multiuser()
        _check_mounts(console, SITE_PARTITIONS)
        console.shell(f"test `hostname` = {name}")
        console.shell(f"ifconfig qe0 | grep 'inet {address} '")
        console.shell(
            f'test "`cat {machine.FORWARD_FILE}`" = {machine.forward_address(name)}'
        )
        for group in customize.USER_GROUPS:
            console.shell(f"groups {customize.USER_NAME} | grep -w {group}")
        _check_user_login(port)
        console.shell("sync")
        console.halt()
        console.quit()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("simulator")
    parser.add_argument("disk", type=Path)
    parser.add_argument("port", type=int)
    parser.add_argument("--machine")
    parser.add_argument("--home", type=Path)
    arguments = parser.parse_args()
    if (arguments.machine is None) != (arguments.home is None):
        parser.error("--machine and --home go together")

    try:
        if arguments.machine is None:
            run(arguments.simulator, arguments.disk, arguments.port)
        else:
            run_site(
                arguments.simulator,
                arguments.disk,
                arguments.home,
                arguments.port,
                arguments.machine,
            )
    except ConsoleError as error:
        print(f"smoke test failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
