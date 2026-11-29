import re

import pytest

from bsdbuild import config
from bsdbuild.smoke import MOUNTED, label_pattern, mount_pattern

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
    assert [partition.mount for partition in MOUNTED] == ["/", "/usr", "/home"]


@pytest.mark.parametrize("partition", MOUNTED)
def test_mount_pattern_matches_mount(partition: config.Partition) -> None:
    assert partition.mount is not None
    assert re.match(mount_pattern(partition), MOUNT_LINES[partition.mount])


def test_root_mount_pattern_rejects_usr() -> None:
    assert not re.match(mount_pattern(config.ROOT), MOUNT_LINES["/usr"])
