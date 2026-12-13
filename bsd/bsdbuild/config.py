"""Site settings and the layout of the disks."""

from collections.abc import Sequence
from dataclasses import dataclass

LABEL = "2BSD11"
HOSTNAME = "pdp11"
# fsck's scratch file for a file system too big for its tables in memory.
FSCK_SCRATCH = "/tmp/fsck"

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
LABEL_SECTORS_PER_CYLINDER = LABEL_SECTORS_PER_TRACK * LABEL_TRACKS_PER_CYLINDER
# What a written label names the drive and its type, as the distribution's
# standalone disklabel names SIMH's.
LABEL_DISK_TYPE = "MSCP"
LABEL_DISK_NAME = "RA82"
# A file system's fragment and block size, in bytes.
FRAGMENT_BYTES = 1024
BLOCK_BYTES = 1024

ROOT_DISK = "ra0"
ROOT_SECTORS = 16 * MEGABYTE_SECTORS
# Under the kernel's limit of 65535 sectors of swap.
SWAP_SECTORS = 16 * MEGABYTE_SECTORS
USR_SECTORS = 1536 * MEGABYTE_SECTORS
HOME_SECTORS = 1024 * MEGABYTE_SECTORS

# The site machines' second disk, holding /home alone, so that a machine's
# system disk can be replaced without it.  SIMH attaches it as unit rq1.
HOME_DISK = "ra1"
HOME_DISK_UNIT = "rq1"
HOME_DISK_SECTORS = 2048 * MEGABYTE_SECTORS
HOME_DISK_BYTES = HOME_DISK_SECTORS * SECTOR_BYTES
HOME_LABEL_SECTORS = HOME_DISK_SECTORS - UC07_RESERVED_SECTORS
HOME_LABEL_CYLINDERS = HOME_DISK_SECTORS // LABEL_SECTORS_PER_CYLINDER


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

# The site machines' system disk: the same, but with HOME's space folded
# into the spare, since /home is on HOME_DISK.
SITE_SPARE = Partition(
    ROOT_DISK, "f", _home_start, LABEL_SECTORS - _home_start, "unused"
)
SITE_PARTITIONS = (ROOT, SWAP, WHOLE, USR, SITE_SPARE)
# HOME_DISK, all /home but for the sector the UC07 doesn't report.
SITE_HOME = Partition(HOME_DISK, "a", 0, HOME_LABEL_SECTORS, FILE_SYSTEM, "/home")
SITE_HOME_WHOLE = Partition(HOME_DISK, "c", 0, HOME_LABEL_SECTORS, "unused")
SITE_HOME_PARTITIONS = (SITE_HOME, SITE_HOME_WHOLE)


def _fstab_line(partition: Partition) -> str | None:
    device = f"/dev/{partition.device}"
    if partition.fstype == SWAP_TYPE:
        return f"{device}\t\tnone\tswap\tsw\t0\t0\n"
    if partition.mount is None:
        return None
    # fsck checks the root first, then the others.
    check_pass = 1 if partition.mount == "/" else 2
    return f"{device}\t\t{partition.mount}\tufs\trw\t1\t{check_pass}\n"


def _label_line(partition: Partition) -> str:
    sizes = "" if partition.fstype == SWAP_TYPE else f" {FRAGMENT_BYTES} {BLOCK_BYTES}"
    return (
        f"  {partition.letter}: {partition.size} {partition.start} "
        f"{partition.fstype}{sizes}\n"
    )


def label_proto(label: str, cylinders: int, partitions: Sequence[Partition]) -> str:
    """Returns a disk label, named label, in the format that disklabel -R
    reads and disklabel prints.

    The label's geometry is LABEL_SECTORS_PER_TRACK and
    LABEL_TRACKS_PER_CYLINDER, with cylinders cylinders.  Letters missing from
    partitions are empty.
    """
    count = max(ord(partition.letter) for partition in partitions) - ord("a") + 1
    return (
        f"type: {LABEL_DISK_TYPE}\n"
        f"disk: {LABEL_DISK_NAME}\n"
        f"label: {label}\n"
        "flags:\n"
        f"bytes/sector: {SECTOR_BYTES}\n"
        f"sectors/track: {LABEL_SECTORS_PER_TRACK}\n"
        f"tracks/cylinder: {LABEL_TRACKS_PER_CYLINDER}\n"
        f"sectors/cylinder: {LABEL_SECTORS_PER_CYLINDER}\n"
        f"cylinders: {cylinders}\n"
        "rpm: 3600\n"
        "interleave: 1\n"
        "trackskew: 0\n"
        "cylinderskew: 0\n"
        "headswitch: 0\n"
        "track-to-track seek: 0\n"
        "drivedata: 0\n"
        "\n"
        f"{count} partitions:\n"
        + "".join(_label_line(partition) for partition in partitions)
    )


def fstab(partitions: Sequence[Partition] = PARTITIONS) -> str:
    """Returns /etc/fstab for partitions."""
    return "".join(line for partition in partitions if (line := _fstab_line(partition)))
