# 2.11BSD disk image

Builds 4 GB 2.11BSD disk images from the distribution tape by driving the
SIMH console: a default image and, from it, a customized image for each
machine in `MACHINES` in the `Makefile`.  Each machine must be in
`custom/hosts`.

Requires `make`, `uv`, `curl`, `bunzip2`, and, to build Open SIMH, `git`
and a C compiler.  `make check` also requires `shellcheck`.  `prlabel` requires a C++17 compiler and Boost.

## Targets

| Target | Result |
|---|---|
| `make` | Fetches the tape if needed and builds every machine's system and home disks |
| `make pdp1183` | Builds one machine's system and home disks |
| `make default` | Builds only the default image |
| `make run-pdp1183` | Boots one machine's disks in SIMH, with no network |
| `make run-lan-pdp1183` | Boots one machine's disks on a copy of the site LAN, with telnet on host port `NAT_PORT` |
| `make run-default` | Boots the default image in SIMH |
| `make sysroot` | Exports the default image's sysroot, for cross-compiling |
| `make release` | Packages the default image, `nat.ini`, `test.ini`, `build-simh.sh`, `open-simh.commit` (`OPEN_SIMH_COMMIT`), the licenses, the sysroot and `SHA256SUMS` in `build/release/`; the image and sysroot names carry `git describe` of the newest `bsd-pl500-r*` tag, such as `2.11BSD_patch500-r3-default.ra92.xz` at tag `bsd-pl500-r3` or `2.11BSD_patch500-r3-4-g2a7c7b6-sysroot.tar.xz` four commits later, or the abbreviated commit hash, such as `2.11BSD_patch500-2a7c7b6-default.ra92.xz`, with no such tag; each ends `-dirty` with uncommitted changes |
| `make smoke` | Boots a copy of the default image; checks its label against `bsdbuild/config.py`, that `fsck -p`, run as `/etc/rc` runs it, finds each file system clean, and each file system with `fsck -f -n` in single-user mode, failing on any report line a sound file system does not give, then logs in over telnet and checks the mounts; then boots copies of `pdp1153`'s disks on the site LAN, checks both labels, each file system, the mounts, the name, the address, `ch`'s `.forward` and groups, and logs in as `ch` over telnet |
| `make simh` | Runs `build-simh.sh`, which fetches Open SIMH at `OPEN_SIMH_COMMIT` and builds its `pdp11`, the default `SIMULATOR` for every build and run; set `SIMULATOR` to use another SIMH `pdp11`, with NAT networking for `run-lan-*` and `smoke` |
| `make check` | Runs ruff, mypy, pytest and shellcheck |
| `make prlabel` | Builds `prlabel`, which prints a disk image's label |
| `make clean` | Removes `build/` |
| `make distclean` | Removes `build/` and `dl/` |

| Directory | Contents |
|---|---|
| `dl/` | The tape and the Open SIMH source |
| `build/` | The default image, each machine's system disk (`2.11BSD_patchN-NAME.ra92`) and home disk (`2.11BSD_patchN-NAME-home.ra92`), the sysroot, `prlabel` and `release/` |
| `build/open-simh-COMMIT/` | Open SIMH's `pdp11` |
| `build/stages/` | The stage images, and stage 8's blank home disk |

## Build steps

Each step produces a stage image from the previous one.  Make reruns a
step when its image is older than its prerequisites.

| Stage | Step | Code | Files |
|---|---|---|---|
| 0 | Writes the disk label | `steps.py` | |
| 1 | Restores root from tape | `steps.py` | |
| 2 | Installs the boot block | `steps.py` | |
| 3 | Creates `/home` and `/usr`, extracts `/usr` and the kernel source, and installs `/etc/fstab` and `/etc/rc.conf` | `steps.py` | `defaults/rc.conf` |
| 4 | Checks the root filesystem | `steps.py` | |
| 5 | Extracts `/usr/src` | `steps.py` | |
| 6 | Runs the carried fixes; see Carried fixes | `steps.py` | `carried/` |
| 7 | Builds the networked `DEFAULT` kernel, `/boot` with `AUTOMULTIUSER` set, and network setup; the default image | `steps.py` | `defaults/` |
| 8 | Relabels the system disk without `/home`, makes `/home` on a blank home disk, and applies the site kernel and shared configuration | `customize.py` | `custom/` |
| Machine | Sets `hostname=` and `address=` in `/etc/rc.conf` on a copy of stage 8's system disk, and writes `ch`'s `.forward` on a copy of its home disk | `machine.py` | `custom/hosts` |

The machines share an image except for those lines.  The address is the
machine's in `custom/hosts`, so bringing up the network needs no name lookup.
Root is aliased to `ch`, whose `.forward` sends to `ch+NAME@murgatroid.com`.
Stage 8 alone has no name, address or `.forward`.

## Site user

| Item | Value |
|---|---|
| Login | `ch`, password `ch` |
| Groups | `staff`, its login group; `wheel`, to `su`; `operator`, to read the raw disks |
| Shell | `/bin/tcsh`, the image's only shell with line editing |
| Dot files | `custom/home/ch/`, installed in `/home/ch` |

## Time zone

The site images use US Pacific time.  The distribution's zoneinfo predates
the daylight saving rules in force since 2007, so `custom/pacific` holds
those rules and the site step compiles it with `zic` into `/etc/localtime`.

## Mail

Send only.  `custom/sendmail.cf` is the distribution's with the local domain
(`DD`) set to `murgatroid.com` and the relay (`DA`) to `smtp.murgatroid.com`;
mail to any other host goes to the relay.  `rc.local` starts
`sendmail -q1h` without `-bd`, so it runs the queue hourly and accepts no
connections.

The distribution's versions of files in `defaults/` and `custom/` are on
the tape, `TAPE_URL` in the `Makefile`.

## Carried fixes

Fixes to the distribution that the build carries until upstream has them:
guest `/bin/sh` scripts in `carried/`, run in name order by stage 6, before
the `DEFAULT` kernel build, so every image has them.  Each names its upstream
report in an `# Upstream:` line, and fails if what it fixes is already fixed,
so that a new patch level shows which to remove.

| Fix | Change | Upstream |
|---|---|---|
| `001-p-tmpdir.sh` | Sets `stdio.h`'s `P_tmpdir` from the missing `/var/tmp` to `/usr/tmp`, and rebuilds `tmpnam` and `tempnam` in `libc.a` and `libc_p.a` | Fixed in the 501 master |
| `002-rc-timed.sh` | Fixes the malformed test in `/etc/rc` that keeps `timed` from starting | Reported 2026-12-04 |
| `003-rc-ramdisk-mkfs.sh` | Fixes `/etc/rc`'s `mkfs` arguments for a ram disk, unused while `RAMSIZE` is 0 | Reported 2026-12-04 |
| `004-rc-accounting.sh` | Makes `/etc/rc` start process accounting only with `accounting=YES`, or unset, in `/etc/rc.conf`; both `rc.conf` files set `NO` | Not reported |

## Disk layout

The image is 4 GB (8,388,608 sectors), under the Emulex UC07's limit of 2^24
sectors per disk.  Set in `bsdbuild/config.py`; the `.ini` files repeat the
size.

| Partition | Mount | Size |
|---|---|---|
| `a` | `/` | 16 MB |
| `b` | swap | 16 MB; the kernel uses at most 65,535 sectors |
| `c` | Whole disk | 8,388,607 sectors |
| `d` | `/usr` | 1.5 GB |
| `e` | `/home` | 1 GB |
| `f` | None; spare | The rest, about 1.5 GB |

The label ends one sector before the image does, inside the unit that the
real machines' UC07 (firmware revision R, type code 4, full capacity mode)
reports for an image of any size N: `(N & ~0xFF) | ((N - 1) & 0xFF)`
sectors.  That is N - 1, or N + 255 when N is a multiple of 256, as here,
the last 255 of which do not exist.  Seen: 2,940,951 sectors reported as
2,940,950, 8,388,608 as 8,388,863 and 4,194,304 as 4,194,559.  Check with
the `ra0: ... size=` line at boot or FRD option 7, List Known Units.

### Site machines

Each machine has two disks, so that its system disk can be replaced without
losing `/home`.  The system disk (`ra0`, SIMH `rq0`) has the layout above,
but with `e` folded into `f`, which is about 2.5 GB.  The home disk (`ra1`,
SIMH `rq1`) is 2 GB (4,194,304 sectors), labeled `MURGATROID-HOME`:

| Partition | Mount | Size |
|---|---|---|
| `a` | `/home` | 4,194,303 sectors |
| `c` | Whole disk | 4,194,303 sectors |

Its label also ends one sector short, for the UC07; check with the
`ra1: ... size=` line at boot.  A machine boots multiuser only with both
disks.

## Default image

| Item | Value |
|---|---|
| Disk label | `2BSD11`; see Disk layout |
| Kernel | `DEFAULT`; the distribution's kernel is `/genunix` |
| Boot | `/boot` built with `AUTOMULTIUSER 1` in `/sys/pdpstand/boot.c`: a cold start counts down 5 seconds, then boots `unix` multiuser; any key but Return stops it and asks for a kernel, booting single-user |
| Login | `root`, no password |
| Time zone | GMT |
| Network | `qe0` at 10.0.2.15/24, gateway 10.0.2.2 (SIMH's NAT network), set in `/etc/rc.conf` |

To boot it with telnet on host port 2323, using a simulator with NAT
networking such as Open SIMH:

    pdp11 nat.ini IMAGE 2323
    telnet localhost 2323

To boot it with no network, and with a second disk for moving files, using
any simulator:

    pdp11 test.ini IMAGE TRANSFER

The guest sees `TRANSFER` as `ra1`, read and written as a tar archive on
`/dev/rra1a`.  SIMH creates it if it doesn't exist.  A new disk has no label,
so the guest runs `disklabel -W ra1` before writing to it.

| Item | `nat.ini` | `test.ini` |
|---|---|---|
| CPU | 11/53, 4 MB, 60 Hz clock | Same |
| `rq0` | 4 GB, the image | Same |
| `rq1` | Disabled | RA92, the transfer disk |
| Network | DELQA on SIMH's NAT network | None |

## Sysroot

`make sysroot` boots a copy of the default image with `test.ini`, archives
these with `tar ch` (following symlinks) to `/dev/rra1a` on a transfer disk
that starts as an empty file, and reads the archive from that file:

| Path | Kept |
|---|---|
| `bin/ld`, `lib/crt0.o`, `lib/libc.a` | All |
| `usr/lib/*.a` | All but the profiled (`_p`), Fortran (`libF77`, `libI77`, `libI66`, `libU77`), kernel (`libkern`) and Ingres libraries; `USR_LIBRARY_NAMES` lists them |
| `usr/include` | `*.h` only; its symlinks lead into the kernel tree, whose sources are left out |

| File in `build/` | Contents |
|---|---|
| `2.11BSD_patch500-sysroot.tar.xz` | The files, sorted, owned by root, with their modes and times; no time, nor any library member's, is later than the newest upstream file's; binaries that are hard links stay hard links, to the first in path order, and the rest are plain |
| `2.11BSD_patch500-sysroot.sha256` | Each file's SHA-256, in `sha256sum` format |

Every build from the same tape gives the same tarball, and `make sysroot`
fails, removing its output, unless the tarball's SHA-256 is
`SYSROOT_SHA256` in the `Makefile`.  Code: `bsdbuild/sysroot.py`.

## SIMH configs

| File | Use |
|---|---|
| `build.ini` | Build steps, which attach a home disk from `bsdbuild/` where needed, and `run-default`; not named `simh.ini`, which Open SIMH runs at startup from the current directory |
| `nat.ini` | The default image with telnet forwarded to a host port; `smoke` |
| `site.ini` | A machine's two disks on a copy of the site LAN; `run-lan-*` and `smoke` |
| `site-console.ini` | A machine's two disks with no network; `run-*` |
| `test.ini` | An image with no network and a transfer disk; `sysroot` |

Open SIMH runs `simh.ini` at startup from `$HOME`, or else from the current
directory, and has no switch to skip it.  Every build step, `sysroot` and
`smoke` run it with `HOME` set to a temporary directory holding an empty
`simh.ini`, so neither runs.  Code: `simh` in `bsdbuild/console.py`.

## Asynchronous I/O

`build.ini`, `site-console.ini` and `test.ini` set `noasynch`.  With Open SIMH's asynchronous
disk I/O, the guest's schedule varies from run to run, and stages 5 and 6,
on the distribution's GENERIC kernel (`MAXUSERS 4`), sometimes print
`coremap: overflow` and hang.  `nat.ini` and `site.ini` keep it, because
Open SIMH's NAT networking needs it.  Any build step or smoke test fails at
once if the guest kernel prints `overflow, lost N clicks` or `panic:`.

## Site LAN in SIMH

`site.ini` attaches the Ethernet to a NAT network that mimics the site LAN:
10.0.0.0/16, gateway 10.0.0.254, and DNS at 10.0.0.240 answered by the host's
resolver.  No other host on that network, such as `chronos`, is reachable.

## CI

`.github/workflows/bsd.yml` runs `make check`, builds all the images and
runs `make smoke` on the Makefile's Open SIMH, and keeps the `make release`
output as a workflow artifact.  A pushed `bsd-pl*` tag publishes that output as a GitHub
release.

## Source

Tape: `TAPE_URL` in the `Makefile`, checked against `TAPE_SHA256`.

Newer patches and install tapes: <ftp://ftp.2bsd.com/2.11BSD/>, the
official site.  The `2bsd-upstream` skill
(`.claude/skills/2bsd-upstream/`) lists what is newer than
`PATCHLEVEL`.

Licenses: `licenses/`, from the w11 project's 2.11BSD kit
(`retro11.de/data/oc_w11/oskits/211bsd_rpset.tgz`).
