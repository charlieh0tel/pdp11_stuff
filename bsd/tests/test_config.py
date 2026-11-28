from bsdbuild import config


def test_disk_matches_simh_ra92_capacity() -> None:
    assert config.DISK_SECTORS == 2940951


def test_label_matches_uc07_unit_size() -> None:
    assert config.LABEL_SECTORS == 2940950


def test_partitions_are_contiguous_and_fill_the_label() -> None:
    assert config.ROOT.start == 0
    assert config.SWAP.start == config.ROOT.size
    assert config.USR.start == config.ROOT.size + config.SWAP.size
    assert config.USR.start + config.USR.size == config.LABEL_SECTORS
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
    )
