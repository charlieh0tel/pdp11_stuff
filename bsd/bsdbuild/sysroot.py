"""Exports a cross-compiling sysroot: sysroot SIMULATOR DISK TRANSFER TARBALL SUMS.

The sysroot holds the startup file, libraries and linker that programs for the
image are built with, and every header under /usr/include, symlinks followed.
The include symlinks lead into the kernel tree, so only headers are kept.
The guest writes them as a tar archive to the transfer disk, an empty file
when the guest starts, which the host then reads.  Times are clamped to the
newest upstream file's, in the tarball and in the libraries' members, so every
build from the same tape and carried fixes gives the same bytes.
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
from bsdbuild.console import LONG_TIMEOUT_SECONDS, ConsoleError, simh

# The libraries in /usr/lib that the sysroot keeps: all but the profiled
# (_p), Fortran, kernel and Ingres ones.
USR_LIBRARY_NAMES = (
    "m", "curses", "termcap", "termlib", "util", "dbm", "mp", "l", "ln", "y",
    "vmf", "stubs", "ident", "errlst", "om",
    "plot", "plotaed", "plotbg", "plotdumb", "plotgigi", "plot2648", "plot7221",
    "plotimagen", "f77plot",
    "300", "300s", "4013", "4014", "450", "2648", "vt0",
)  # fmt: skip
USR_LIBRARIES = tuple(f"usr/lib/lib{name}.a" for name in USR_LIBRARY_NAMES)
BINARIES = ("bin/ld", "lib/crt0.o", "lib/libc.a", *USR_LIBRARIES)
INCLUDE_DIR = "usr/include"
# What the guest archives, which the host then narrows to the sysroot: a glob
# for the libraries keeps the command within the guest's 256-byte line.
GUEST_PATHS = (INCLUDE_DIR, "bin/ld", "lib/crt0.o", "lib/libc.a", "usr/lib/*.a")
HEADER_SUFFIX = ".h"
# Boots the image with the transfer disk as ra1.
CONFIG = Path(__file__).parent.parent / "test.ini"
TRANSFER_DISK = "ra1"
# With no label, the driver makes partition a cover the whole disk.
TRANSFER_DEVICE = f"/dev/r{TRANSFER_DISK}a"
OWNER_ID = 0
# The newest upstream file's time (usr/include/sys/param.h, patch level 500):
# 2026-10-31 03:00:41 UTC.  Files that the build generates, such as
# sys/localopts.h, get this instead of their build time.
NEWEST_UPSTREAM_MTIME = 1793415641
XZ_PRESET: Final = 9
# ar(5): the magic string, then each member's 60-byte header, ending in the
# header magic, and its contents, padded to an even length.  The header's
# fields are fixed-width ASCII.
ARCHIVE_MAGIC = b"!<arch>\n"
ARCHIVE_HEADER_BYTES = 60
ARCHIVE_HEADER_MAGIC = b"`\n"
ARCHIVE_DATE = slice(16, 28)
ARCHIVE_SIZE = slice(48, 58)
ARCHIVE_HEADER_END = slice(58, 60)


def _header(name: str) -> bool:
    return name.startswith(f"{INCLUDE_DIR}/") and name.endswith(HEADER_SUFFIX)


def _wanted(name: str) -> bool:
    return name in BINARIES or _header(name)


def clamp_archive_dates(name: str, data: bytes) -> bytes:
    """Returns the archive with no member dated after NEWEST_UPSTREAM_MTIME.

    ar(1) and ranlib(1) record the build's time in a library that a carried fix
    rebuilds.  ld(1) still finds the table of contents current, because the
    tarball clamps the archive's own time too, and only a later archive time
    makes it stale.
    """
    if not data.startswith(ARCHIVE_MAGIC):
        raise ValueError(f"{name} is not an archive")
    output = bytearray(data)
    offset = len(ARCHIVE_MAGIC)
    while offset < len(data):
        header = data[offset : offset + ARCHIVE_HEADER_BYTES]
        if (
            len(header) != ARCHIVE_HEADER_BYTES
            or header[ARCHIVE_HEADER_END] != ARCHIVE_HEADER_MAGIC
        ):
            raise ValueError(f"{name} has a bad member header at byte {offset}")
        date = min(int(header[ARCHIVE_DATE]), NEWEST_UPSTREAM_MTIME)
        field = ARCHIVE_DATE.stop - ARCHIVE_DATE.start
        output[offset + ARCHIVE_DATE.start : offset + ARCHIVE_DATE.stop] = (
            str(date).ljust(field).encode("ascii")
        )
        size = int(header[ARCHIVE_SIZE])
        offset += ARCHIVE_HEADER_BYTES + size + size % 2
    return bytes(output)


# A sysroot file's tar header, for its mode and time, and its contents.
SysrootFile = tuple[tarfile.TarInfo, bytes]


def read_files(guest_tarball: BinaryIO) -> dict[str, SysrootFile]:
    """Maps each sysroot path to its file in the guest's tarball.

    A hard-link member stands for the file it links to.  Reading stops at the
    tarball's end, so whatever follows it on the transfer disk doesn't matter.
    Archives' member dates are clamped.
    """
    files: dict[str, SysrootFile] = {}
    with tarfile.open(fileobj=guest_tarball, mode="r:") as archive:
        for member in archive.getmembers():
            if not ((member.isfile() or member.islnk()) and _wanted(member.name)):
                continue
            contents = archive.extractfile(member)
            if contents is None:
                raise ValueError(f"cannot read {member.name} from the guest's tarball")
            data = contents.read()
            # Some libraries, such as libdbm.a, are a single object file.
            if data.startswith(ARCHIVE_MAGIC):
                data = clamp_archive_dates(member.name, data)
            files[member.name] = (member, data)
    missing = [name for name in BINARIES if name not in files]
    if missing:
        raise ValueError(f"the guest's tarball lacks {', '.join(missing)}")
    if not any(name.startswith(f"{INCLUDE_DIR}/") for name in files):
        raise ValueError(f"the guest's tarball has no headers in {INCLUDE_DIR}")
    return files


def hard_links(files: Mapping[str, SysrootFile]) -> dict[str, str]:
    """Maps each binary that is a hard link to another to the first of its
    links in path order.

    Headers are left out: tar ch reaches some through more than one of the
    include symlinks, and records the later ones as hard links.
    """
    # The links of each binary, keyed by the guest tarball's first path.
    groups: dict[str, list[str]] = {}
    for name in sorted(files):
        member = files[name][0]
        if _header(name):
            continue
        first = member.linkname if member.islnk() else name
        groups.setdefault(first, []).append(name)
    links: dict[str, str] = {}
    for group in groups.values():
        target, *others = sorted(group)
        links.update(dict.fromkeys(others, target))
    return links


def tarball(files: Mapping[str, SysrootFile]) -> bytes:
    """Returns the sysroot as an xz tarball, in path order.

    Binaries that are hard links stay hard links; every other file is plain.
    It keeps each file's mode and modification time, no later than
    NEWEST_UPSTREAM_MTIME, owned by root, so every build from the same tape
    gives the same bytes.
    """
    links = hard_links(files)
    output = io.BytesIO()
    with tarfile.open(
        fileobj=output, mode="w:xz", format=tarfile.USTAR_FORMAT, preset=XZ_PRESET
    ) as archive:
        for name in sorted(files):
            member, data = files[name]
            info = tarfile.TarInfo(name)
            info.mode = member.mode
            info.mtime = min(member.mtime, NEWEST_UPSTREAM_MTIME)
            info.uid = info.gid = OWNER_ID
            if name in links:
                info.type = tarfile.LNKTYPE
                info.linkname = links[name]
                archive.addfile(info)
            else:
                info.size = len(data)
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
    paths = " ".join(GUEST_PATHS)
    # Empty, so that no earlier archive survives; SIMH reads it as zeros.
    transfer.write_bytes(b"")
    with simh(program, CONFIG, disk, transfer) as console:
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
