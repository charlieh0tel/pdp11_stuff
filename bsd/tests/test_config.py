from pathlib import Path

from bsdbuild import config

BSD_DIR = Path(__file__).parent.parent


def test_disk_is_4_gigabytes_under_the_uc07_limit() -> None:
    assert config.DISK_BYTES == 4 * 2**30
    assert config.DISK_SECTORS < 2**24


def test_label_geometry_covers_the_disk() -> None:
    sectors = (
        config.LABEL_SECTORS_PER_TRACK
        * config.LABEL_TRACKS_PER_CYLINDER
        * config.LABEL_CYLINDERS
    )
    assert sectors == config.DISK_SECTORS
    assert config.LABEL_CYLINDERS <= 4096


def test_label_matches_uc07_unit_size() -> None:
    assert config.LABEL_SECTORS == config.DISK_SECTORS - 1


def test_swap_fits_the_kernel_limit() -> None:
    assert config.SWAP.size <= 65535


def test_partitions_are_contiguous_and_fill_the_label() -> None:
    assert config.ROOT.start == 0
    assert config.SWAP.start == config.ROOT.size
    assert config.USR.start == config.ROOT.size + config.SWAP.size
    assert config.HOME.start == config.USR.start + config.USR.size
    assert config.SPARE.start == config.HOME.start + config.HOME.size
    assert config.SPARE.start + config.SPARE.size == config.LABEL_SECTORS
    assert config.WHOLE.size == config.LABEL_SECTORS


def test_device_names() -> None:
    assert config.ROOT.device == "ra0a"
    assert config.USR.device == "ra0d"


def test_partitions_are_in_label_order() -> None:
    letters = [partition.letter for partition in config.PARTITIONS]
    assert letters == sorted(letters)


def test_fstab() -> None:
    assert config.fstab() == (
        "/dev/ra0a\t\t/\tufs\trw\t1\t1\n"
        "/dev/ra0b\t\tnone\tswap\tsw\t0\t0\n"
        "/dev/ra0d\t\t/usr\tufs\trw\t1\t2\n"
        "/dev/ra0e\t\t/home\tufs\trw\t1\t2\n"
    )


def test_simh_configs_match_the_disk_size() -> None:
    line = f"set -L rq0 rauser={config.DISK_SECTORS}\n"
    for name in ("build.ini", "nat.ini", "site.ini", "test.ini"):
        assert line in (BSD_DIR / name).read_text(), name


def test_only_networkless_configs_disable_asynchronous_io() -> None:
    for name, disabled in (
        ("build.ini", True),
        ("test.ini", True),
        ("nat.ini", False),
        ("site.ini", False),
    ):
        assert ("set noasynch\n" in (BSD_DIR / name).read_text()) == disabled, name
