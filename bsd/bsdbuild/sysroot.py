"""Exports a cross-compiling sysroot: sysroot SIMULATOR DISK TRANSFER TARBALL SUMS.

The sysroot holds the startup file, libraries and linker that programs for the
image are built with, and every header under /usr/include, symlinks followed.
The include symlinks lead into the kernel tree, so only headers are kept.
The guest writes them as a tar archive to the transfer disk, an empty file
when the guest starts, which the host then reads.
"""

import argparse
import hashlib
import io
import sys
import tarfile
from collections.abc import Mapping
from pathlib import Path
from typing import BinaryIO, Final

from bsdbuild import config
from bsdbuild.console import LONG_TIMEOUT_SECONDS, ConsoleError, spawned

BINARIES = ("bin/ld", "lib/crt0.o", "lib/libc.a", "usr/lib/libm.a")
INCLUDE_DIR = "usr/include"
HEADER_SUFFIX = ".h"
# Boots the image with the transfer disk as ra1.
CONFIG = Path(__file__).parent.parent / "test.ini"
TRANSFER_DISK = "ra1"
# With no label, the driver makes partition a cover the whole disk.
TRANSFER_DEVICE = f"/dev/r{TRANSFER_DISK}a"
OWNER_ID = 0
# The newest upstream file's time (usr/include/sys/mount.h, patch level 457):
# 2019-11-18 13:57:12 UTC.  Files that the build generates, such as
# sys/localopts.h, get this instead of their build time.
NEWEST_UPSTREAM_MTIME = 1574085432
XZ_PRESET: Final = 9


def _wanted(name: str) -> bool:
    return name in BINARIES or (
        name.startswith(f"{INCLUDE_DIR}/") and name.endswith(HEADER_SUFFIX)
    )


# A sysroot file's tar header, for its mode and time, and its contents.
SysrootFile = tuple[tarfile.TarInfo, bytes]


def read_files(guest_tarball: BinaryIO) -> dict[str, SysrootFile]:
    """Maps each sysroot path to its file in the guest's tarball.

    A hard-link member stands for the file it links to.  Reading stops at the
    tarball's end, so whatever follows it on the transfer disk doesn't matter.
    """
    files: dict[str, SysrootFile] = {}
    with tarfile.open(fileobj=guest_tarball, mode="r:") as archive:
        for member in archive.getmembers():
            if not ((member.isfile() or member.islnk()) and _wanted(member.name)):
                continue
            contents = archive.extractfile(member)
            if contents is None:
                raise ValueError(f"cannot read {member.name} from the guest's tarball")
            files[member.name] = (member, contents.read())
    missing = [name for name in BINARIES if name not in files]
    if missing:
        raise ValueError(f"the guest's tarball lacks {', '.join(missing)}")
    if not any(name.startswith(f"{INCLUDE_DIR}/") for name in files):
        raise ValueError(f"the guest's tarball has no headers in {INCLUDE_DIR}")
    return files


def tarball(files: Mapping[str, SysrootFile]) -> bytes:
    """Returns the sysroot as an xz tarball of plain files, in path order.

    It keeps each file's mode and modification time, no later than
    NEWEST_UPSTREAM_MTIME, owned by root, so every build from the same tape
    gives the same bytes.
    """
    output = io.BytesIO()
    with tarfile.open(
        fileobj=output, mode="w:xz", format=tarfile.USTAR_FORMAT, preset=XZ_PRESET
    ) as archive:
        for name in sorted(files):
            member, data = files[name]
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = member.mode
            info.mtime = min(member.mtime, NEWEST_UPSTREAM_MTIME)
            info.uid = info.gid = OWNER_ID
            archive.addfile(info, io.BytesIO(data))
    return output.getvalue()


def sha256_list(files: Mapping[str, SysrootFile]) -> str:
    """Returns sha256sum(1) lines for the files, in path order."""
    return "".join(
        f"{hashlib.sha256(files[name][1]).hexdigest()}  {name}\n"
        for name in sorted(files)
    )


def _export(program: str, disk: Path, transfer: Path) -> None:
    usr = config.USR.device
    paths = " ".join((INCLUDE_DIR, *BINARIES))
    # Empty, so that no earlier archive survives; SIMH reads it as zeros.
    transfer.write_bytes(b"")
    with spawned(program, [str(CONFIG), str(disk), str(transfer)]) as console:
        console.boot_to_single_user("rq0")
        console.shell(f"mount /dev/{usr} /usr")
        # The label sector is write-protected until this.
        console.shell(f"disklabel -W {TRANSFER_DISK}")
        console.shell(
            f"cd /; tar chf {TRANSFER_DEVICE} {paths}", timeout=LONG_TIMEOUT_SECONDS
        )
        console.shell(f"umount /dev/{usr}")
        console.shell("sync")
        console.halt()
        console.quit()


def _write(path: Path, data: bytes) -> None:
    temporary = path.with_name(f"{path.name}.tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("simulator")
    parser.add_argument("disk", type=Path)
    parser.add_argument("transfer", type=Path)
    parser.add_argument("tarball", type=Path)
    parser.add_argument("sums", type=Path)
    arguments = parser.parse_args()

    try:
        _export(arguments.simulator, arguments.disk, arguments.transfer)
        with arguments.transfer.open("rb") as guest_tarball:
            files = read_files(guest_tarball)
    except (ConsoleError, ValueError, tarfile.TarError) as error:
        print(f"exporting the sysroot failed: {error}", file=sys.stderr)
        return 1
    _write(arguments.tarball, tarball(files))
    _write(arguments.sums, sha256_list(files).encode("ascii"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
