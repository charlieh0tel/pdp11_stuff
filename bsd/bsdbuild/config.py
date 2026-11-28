"""Site settings and the layout of the RA92 disk."""

from dataclasses import dataclass

LABEL = "2BSD11"
HOSTNAME = "pdp11"

CYLINDERS = 3099
SECTORS_PER_CYLINDER = 73 * 13
SECTOR_BYTES = 512
DISK_SECTORS = CYLINDERS * SECTORS_PER_CYLINDER
DISK_BYTES = DISK_SECTORS * SECTOR_BYTES
# The Emulex UC07 SCSI adapter on the real machines keeps the image's last
# sector and reports a unit one sector smaller, so the label stops short of it.
UC07_RESERVED_SECTORS = 1
LABEL_SECTORS = DISK_SECTORS - UC07_RESERVED_SECTORS

ROOT_DISK = "ra0"
ROOT_CYLINDERS = 12
SWAP_CYLINDERS = 9


FILE_SYSTEM = "2.11BSD"
SWAP_TYPE = "swap"


@dataclass(frozen=True)
class Partition:
    """One disk label entry; start and size are in sectors.  mount is where
    /etc/fstab mounts it, or None if it isn't mounted."""

    letter: str
    start: int
    size: int
    fstype: str
    mount: str | None = None

    @property
    def device(self) -> str:
        return f"{ROOT_DISK}{self.letter}"


_root_sectors = ROOT_CYLINDERS * SECTORS_PER_CYLINDER
_swap_sectors = SWAP_CYLINDERS * SECTORS_PER_CYLINDER
_usr_start = _root_sectors + _swap_sectors

ROOT = Partition("a", 0, _root_sectors, FILE_SYSTEM, "/")
SWAP = Partition("b", _root_sectors, _swap_sectors, SWAP_TYPE)
WHOLE = Partition("c", 0, LABEL_SECTORS, "unused")
USR = Partition("d", _usr_start, LABEL_SECTORS - _usr_start, FILE_SYSTEM, "/usr")
# Every partition, in label order.
PARTITIONS = (ROOT, SWAP, WHOLE, USR)


def _fstab_line(partition: Partition) -> str | None:
    device = f"/dev/{partition.device}"
    if partition.fstype == SWAP_TYPE:
        return f"{device}\t\tnone\tswap\tsw\t0\t0\n"
    if partition.mount is None:
        return None
    # fsck checks the root first, then the others.
    check_pass = 1 if partition.mount == "/" else 2
    return f"{device}\t\t{partition.mount}\tufs\trw\t1\t{check_pass}\n"


def fstab() -> str:
    """Returns /etc/fstab for PARTITIONS."""
    return "".join(line for partition in PARTITIONS if (line := _fstab_line(partition)))
