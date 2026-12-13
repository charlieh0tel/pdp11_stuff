import re

import pytest

from bsdbuild import config
from bsdbuild.smoke import (
    FSCK_SOUND_PATTERNS,
    clean_pattern,
    label_pattern,
    mount_pattern,
    mounted,
)

# Lines of disklabel's output for the default image.
DISKLABEL_LINES = {
    "a": "  a: 32768 0  2.11BSD    1024 1024 \t# (Cyl. 0 - 15)",
    "b": "  b: 32768 32768  swap               \t# (Cyl. 16 - 31)",
    "c": "  c: 8388607 0  unused    1024 1024 \t# (Cyl. 0 - 4095*)",
}

# Lines of mount's output for the default image.
MOUNT_LINES = {
    "/": "/dev/ra0a on /",
    "/usr": "/dev/ra0d on /usr",
    "/home": "/dev/ra0e on /home",
}


@pytest.mark.parametrize("partition", [config.ROOT, config.SWAP, config.WHOLE])
def test_label_pattern_matches_disklabel(partition: config.Partition) -> None:
    assert re.match(label_pattern(partition), DISKLABEL_LINES[partition.letter])


def test_label_pattern_rejects_another_size() -> None:
    assert not re.match(label_pattern(config.ROOT), DISKLABEL_LINES["b"])


def test_mounted_partitions() -> None:
    assert [partition.mount for partition in mounted(config.PARTITIONS)] == [
        "/",
        "/usr",
        "/home",
    ]


@pytest.mark.parametrize("partition", mounted(config.PARTITIONS))
def test_mount_pattern_matches_mount(partition: config.Partition) -> None:
    assert partition.mount is not None
    assert re.match(mount_pattern(partition), MOUNT_LINES[partition.mount])


def test_root_mount_pattern_rejects_usr() -> None:
    assert not re.match(mount_pattern(config.ROOT), MOUNT_LINES["/usr"])


# fsck -f -n's report on a sound file system.
FSCK_SOUND_REPORT = """\
** /dev/rra0e (NO WRITE)
File System: /home

** Last Mounted on /home
** Phase 1 - Check Blocks and Sizes
** Phase 2 - Check Pathnames
** Phase 3 - Check Connectivity
** Phase 4 - Check Reference Counts
** Phase 5 - Check Free List
2 files, 2 used, 1044479 free
Marking file system clean
"""

# The lines fsck -f -n adds, still exiting 0, for a bad directory link count.
FSCK_DAMAGE_LINES = [
    "LINK COUNT DIR I=2  OWNER=root MODE=40755",
    "SIZE=512 MTIME=Nov 29 04:57 2026  COUNT 7 SHOULD BE 3",
    "ADJUST?  no",
]


def _sound(line: str) -> bool:
    return any(re.search(pattern, line) for pattern in FSCK_SOUND_PATTERNS)


def test_fsck_sound_patterns_accept_sound_report() -> None:
    for line in FSCK_SOUND_REPORT.splitlines():
        assert _sound(line), line


@pytest.mark.parametrize("line", FSCK_DAMAGE_LINES)
def test_fsck_sound_patterns_reject_damage(line: str) -> None:
    assert not _sound(line)


@pytest.mark.parametrize(
    ("partition", "line"),
    [
        (config.ROOT, "/dev/ra0a: file system is clean; not checking"),
        (config.USR, "/dev/rra0d: file system is clean; not checking"),
        (config.SITE_HOME, "/dev/rra1a: file system is clean; not checking"),
    ],
)
def test_clean_pattern_matches_fsck_preen(
    partition: config.Partition, line: str
) -> None:
    assert re.search(clean_pattern(partition), line)


def test_clean_pattern_rejects_a_checked_file_system() -> None:
    assert not re.search(
        clean_pattern(config.SITE_HOME), "/dev/rra1a: 8 files, 8 used, 2093048 free"
    )
