import fnmatch
import hashlib
import io
import tarfile

import pytest

from bsdbuild.sysroot import (
    ARCHIVE_MAGIC,
    BINARIES,
    GUEST_PATHS,
    INCLUDE_DIR,
    NEWEST_UPSTREAM_MTIME,
    clamp_archive_dates,
    hard_links,
    read_files,
    sha256_list,
    tarball,
)

HEADER = "usr/include/sys/types.h"
MODE = 0o444
MTIME = 600000000
# Bytes after the tarball's end, as tar's last record leaves on the disk.
TRANSFER_LEFTOVERS = b"leftover" * 512


def _archive(members: list[tuple[str, int, bytes]]) -> bytes:
    """Returns an ar(5) archive of (name, date, contents) members."""
    output = bytearray(ARCHIVE_MAGIC)
    for name, date, data in members:
        output += (
            f"{name:<16}{date:<12}{0:<6}{10:<6}{0o100755:<8o}{len(data):<10}`\n"
        ).encode("ascii")
        output += data + b"\n" * (len(data) % 2)
    return bytes(output)


def _guest_tarball(
    files: dict[str, bytes], links: dict[str, str] | None = None
) -> io.BytesIO:
    """Returns a tarball like the guest's: files, then hard links to them,
    followed by leftovers on the transfer disk."""
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        directory = tarfile.TarInfo("usr/include")
        directory.type = tarfile.DIRTYPE
        tar.addfile(directory)
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = MODE
            info.mtime = MTIME
            tar.addfile(info, io.BytesIO(data))
        for name, target in (links or {}).items():
            info = tarfile.TarInfo(name)
            info.type = tarfile.LNKTYPE
            info.linkname = target
            tar.addfile(info)
    output.write(TRANSFER_LEFTOVERS)
    output.seek(0)
    return output


def _sysroot_inputs() -> dict[str, bytes]:
    files = {
        name: _archive([("x.o", MTIME, name.encode())])
        if name.endswith(".a")
        else name.encode()
        for name in BINARIES
    }
    files[HEADER] = b"typedef int x;"
    return files


def test_keeps_binaries_and_headers() -> None:
    files = read_files(_guest_tarball(_sysroot_inputs()))
    assert sorted(files) == sorted([*BINARIES, HEADER])
    assert files[HEADER][1] == b"typedef int x;"


def test_drops_kernel_sources_and_other_files() -> None:
    others = (
        "usr/include/pdp/machdep.c",
        "usr/include/stand/Makefile",
        "usr/include/pascal/unixio.i",
        "lib/libm.a",
        "usr/lib/libc.h",
    )
    inputs = _sysroot_inputs() | {name: b"" for name in others}
    assert sorted(read_files(_guest_tarball(inputs))) == sorted([*BINARIES, HEADER])


def test_hard_link_gets_its_targets_contents() -> None:
    link = "usr/include/machine/types.h"
    files = read_files(_guest_tarball(_sysroot_inputs(), {link: HEADER}))
    assert files[link][1] == files[HEADER][1]


def test_missing_binary_is_an_error() -> None:
    inputs = _sysroot_inputs()
    del inputs["lib/libc.a"]
    with pytest.raises(ValueError, match="lib/libc.a"):
        read_files(_guest_tarball(inputs))


def test_missing_headers_are_an_error() -> None:
    inputs = _sysroot_inputs()
    del inputs[HEADER]
    with pytest.raises(ValueError, match="no headers"):
        read_files(_guest_tarball(inputs))


def test_tarball_is_reproducible_and_sorted() -> None:
    files = read_files(_guest_tarball(_sysroot_inputs()))
    data = tarball(files)
    assert data == tarball(files)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        members = archive.getmembers()
    assert [member.name for member in members] == sorted(files)
    assert all(member.isfile() for member in members)
    assert {(member.mode, member.mtime, member.uid) for member in members} == {
        (MODE, MTIME, 0)
    }


def test_tarball_clamps_build_times() -> None:
    files = read_files(_guest_tarball(_sysroot_inputs()))
    files[HEADER][0].mtime = NEWEST_UPSTREAM_MTIME + 1
    with tarfile.open(fileobj=io.BytesIO(tarball(files))) as archive:
        times = {member.name: member.mtime for member in archive.getmembers()}
    assert times[HEADER] == NEWEST_UPSTREAM_MTIME
    assert times["bin/ld"] == MTIME


def test_sha256_list_is_sha256sum_format() -> None:
    files = read_files(_guest_tarball(_sysroot_inputs()))
    lines = sha256_list(files).splitlines()
    assert lines[0] == f"{hashlib.sha256(b'bin/ld').hexdigest()}  bin/ld"
    assert [line.split("  ")[1] for line in lines] == sorted(files)


def test_clamp_archive_dates_clamps_only_later_dates() -> None:
    late = NEWEST_UPSTREAM_MTIME + 3
    archive = _archive([("__.SYMDEF", late, b"odd"), ("tmpnam.o", MTIME, b"even")])
    assert clamp_archive_dates("libc.a", archive) == _archive(
        [("__.SYMDEF", NEWEST_UPSTREAM_MTIME, b"odd"), ("tmpnam.o", MTIME, b"even")]
    )


def test_clamp_archive_dates_rejects_non_archive() -> None:
    with pytest.raises(ValueError, match="not an archive"):
        clamp_archive_dates("libc.a", b"lib/libc.a")


def test_clamp_archive_dates_rejects_truncated_member() -> None:
    archive = _archive([("x.o", MTIME, b"data")])
    with pytest.raises(ValueError, match="bad member header"):
        clamp_archive_dates("libc.a", archive + archive[len(ARCHIVE_MAGIC) :][:30])


def test_read_files_clamps_library_dates() -> None:
    late = _archive([("x.o", NEWEST_UPSTREAM_MTIME + 1, b"x")])
    inputs = _sysroot_inputs() | {"lib/libc.a": late}
    files = read_files(_guest_tarball(inputs))
    assert files["lib/libc.a"][1] == _archive([("x.o", NEWEST_UPSTREAM_MTIME, b"x")])


def _linked_libraries() -> dict[str, tarfile.TarInfo]:
    """Returns the tarball's members when the guest's tarball has
    lib/libc.a as a hard link to usr/lib/libm.a, later in path order."""
    inputs = _sysroot_inputs()
    del inputs["lib/libc.a"]
    files = read_files(_guest_tarball(inputs, {"lib/libc.a": "usr/lib/libm.a"}))
    with tarfile.open(fileobj=io.BytesIO(tarball(files))) as archive:
        return {member.name: member for member in archive.getmembers()}


def test_tarball_links_binaries_to_the_first_in_path_order() -> None:
    members = _linked_libraries()
    assert members["lib/libc.a"].isfile()
    assert members["usr/lib/libm.a"].islnk()
    assert members["usr/lib/libm.a"].linkname == "lib/libc.a"


def test_hard_links_leave_out_headers() -> None:
    link = "usr/include/machine/types.h"
    files = read_files(_guest_tarball(_sysroot_inputs(), {link: HEADER}))
    assert hard_links(files) == {}
    with tarfile.open(fileobj=io.BytesIO(tarball(files))) as archive:
        assert archive.getmember(link).isfile()


def test_link_to_an_unwanted_file_is_plain() -> None:
    inputs = _sysroot_inputs()
    inputs["usr/lib/libom_p.a"] = inputs.pop("lib/libc.a")
    files = read_files(_guest_tarball(inputs, {"lib/libc.a": "usr/lib/libom_p.a"}))
    assert hard_links(files) == {}
    with tarfile.open(fileobj=io.BytesIO(tarball(files))) as archive:
        assert archive.getmember("lib/libc.a").isfile()


@pytest.mark.parametrize("name", BINARIES)
def test_guest_archives_every_binary(name: str) -> None:
    assert any(fnmatch.fnmatchcase(name, path) for path in GUEST_PATHS)


def test_guest_command_fits_the_guest_line() -> None:
    # The guest's canonical input line holds 255 characters and a newline.
    command = f"cd /; tar chf /dev/rra1a {' '.join(GUEST_PATHS)}; echo STATUS=$?=END"
    assert len(command) < 256
    assert INCLUDE_DIR in GUEST_PATHS


@pytest.mark.parametrize("name", BINARIES)
def test_binaries_leave_out_profiled_and_fortran_libraries(name: str) -> None:
    assert not name.endswith("_p.a")
    assert not any(f"lib{lib}" in name for lib in ("F77", "I77", "I66", "U77"))


def test_read_files_keeps_an_object_library() -> None:
    # libdbm.a and others on the tape are a single a.out object file.
    inputs = _sysroot_inputs() | {"usr/lib/libdbm.a": b"\x07\x01object"}
    files = read_files(_guest_tarball(inputs))
    assert files["usr/lib/libdbm.a"][1] == b"\x07\x01object"
