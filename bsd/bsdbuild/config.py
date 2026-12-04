"""Site settings and the layout of the disk."""

from collections.abc import Sequence
from dataclasses import dataclass

LABEL = "2BSD11"
HOSTNAME = "pdp11"

SECTOR_BYTES = 512
MEGABYTE_SECTORS = 2**20 // SECTOR_BYTES
# Under the Emulex UC07's limit of 2**24 sectors (8 GB) per disk.
DISK_SECTORS = 4096 * MEGABYTE_SECTORS
DISK_BYTES = DISK_SECTORS * SECTOR_BYTES
# The Emulex UC07 SCSI adapter on the real machines (type code 4, full capacity
# mode) reports a unit one sector smaller than the image, so the label stops
# short of the last sector.
UC07_RESERVED_SECTORS = 1
LABEL_SECTORS = DISK_SECTORS - UC07_RESERVED_SECTORS

# The label's geometry.  The label program sets the unit size to whole
# cylinders, at most 4096, so this is exactly DISK_SECTORS; MSCP addresses
# sectors by number, so the geometry has no other effect.
LABEL_SECTORS_PER_TRACK = 64
LABEL_TRACKS_PER_CYLINDER = 32
LABEL_CYLINDERS = 4096

ROOT_DISK = "ra0"
ROOT_SECTORS = 16 * MEGABYTE_SECTORS
# Under the kernel's limit of 65535 sectors of swap.
SWAP_SECTORS = 16 * MEGABYTE_SECTORS
USR_SECTORS = 1536 * MEGABYTE_SECTORS
HOME_SECTORS = 1024 * MEGABYTE_SECTORS


FILE_SYSTEM = "2.11BSD"
SWAP_TYPE = "swap"


@dataclass(frozen=True)
class Partition:
    """One disk label entry of disk, such as ra0; start and size are in
    sectors.  mount is where /etc/fstab mounts it, or None if it isn't
    mounted."""

    disk: str
    letter: str
    start: int
    size: int
    fstype: str
    mount: str | None = None

    @property
    def device(self) -> str:
        return f"{self.disk}{self.letter}"


_usr_start = ROOT_SECTORS + SWAP_SECTORS
_home_start = _usr_start + USR_SECTORS
_spare_start = _home_start + HOME_SECTORS

ROOT = Partition(ROOT_DISK, "a", 0, ROOT_SECTORS, FILE_SYSTEM, "/")
SWAP = Partition(ROOT_DISK, "b", ROOT_SECTORS, SWAP_SECTORS, SWAP_TYPE)
WHOLE = Partition(ROOT_DISK, "c", 0, LABEL_SECTORS, "unused")
USR = Partition(ROOT_DISK, "d", _usr_start, USR_SECTORS, FILE_SYSTEM, "/usr")
HOME = Partition(ROOT_DISK, "e", _home_start, HOME_SECTORS, FILE_SYSTEM, "/home")
# The rest of the disk, with no file system, for later use.  Being last, it
# also absorbs any difference from what the UC07 reports.
SPARE = Partition(ROOT_DISK, "f", _spare_start, LABEL_SECTORS - _spare_start, "unused")
# Every partition, in label order.
PARTITIONS = (ROOT, SWAP, WHOLE, USR, HOME, SPARE)


def _fstab_line(partition: Partition) -> str | None:
    device = f"/dev/{partition.device}"
    if partition.fstype == SWAP_TYPE:
        return f"{device}\t\tnone\tswap\tsw\t0\t0\n"
    if partition.mount is None:
        return None
    # fsck checks the root first, then the others.
    check_pass = 1 if partition.mount == "/" else 2
    return f"{device}\t\t{partition.mount}\tufs\trw\t1\t{check_pass}\n"


def fstab(partitions: Sequence[Partition] = PARTITIONS) -> str:
    """Returns /etc/fstab for partitions."""
    return "".join(line for partition in partitions if (line := _fstab_line(partition)))
