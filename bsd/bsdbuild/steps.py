"""The steps through the kernel; each starts at the simulator's first prompt."""

from pathlib import Path

from bsdbuild import config
from bsdbuild.console import BOOT_PROMPT, LONG_TIMEOUT_SECONDS, Console

DEFAULTS_DIR = Path(__file__).parent.parent / "defaults"
# Fixes to the distribution that this build carries until upstream has them,
# guest shell scripts run in name order.
CARRIED_DIR = Path(__file__).parent.parent / "carried"
CARRIED_SCRIPT = "/tmp/carried.sh"

TOP_MENU = "d(isplay) D(efault) m(odify) w(rite) q(uit)? "
MODIFY_MENU = "d(isplay) g(eometry) m(isc) p(artitions) q(uit)? "
GEOMETRY_MENU = "d(isplay) s(ector/trk) t(rk/cyl) c(yl) S(ector/cyl) q(uit)? "
MISC_MENU = "d(isplay) t(ype) n(ame) l(abel) f(lags) r(pm) D(rivedata) q(uit)? "
PARTITIONS_MENU = "d(isplay) n(umber) s(elect) q(uit)? "
PARTITION_MENU = "d(isplay) z(ero) t(ype) o(ffset) s(ize) f(rag) F(size) q(uit)? "

TAPE_DISKLABEL = "ts(0,1)"
TAPE_MKFS = "ts(0,2)"
TAPE_RESTOR = "ts(0,3)"
TAPE_ROOT_DUMP = "ts(0,5)"
STANDALONE_DISK = "ra(0,0)"
DISK_KERNEL = "ra(0,0,0)unix"
TAPE_DEVICE = "/dev/rmt12"
# The standalone programs' source, with /boot's; its boot.c chooses with
# AUTOMULTIUSER whether a cold start asks for a kernel or counts down to one.
PDPSTAND_DIR = "/sys/pdpstand"
AUTOMULTIUSER_OFF = "#define AUTOMULTIUSER 0"
AUTOMULTIUSER_ON = "#define AUTOMULTIUSER 1"
BOOT_SOURCE_COPY = "/tmp/boot.c"
# The default image's time zone, in /usr/share/zoneinfo.
TIME_ZONE = "GMT"

# Tape file numbers, counted from the rewound tape.
TAPE_FILE_USR = 6
TAPE_FILE_USR_SRC = 8

MKFS_PROMPTS = 4


def _set_partition(console: Console, partition: config.Partition) -> None:
    console.respond(MODIFY_MENU, "p")
    console.respond(PARTITIONS_MENU, "s")
    console.send(partition.letter)
    console.respond(PARTITION_MENU, "o")
    console.answer(BOOT_PROMPT, str(partition.start))
    console.respond(PARTITION_MENU, "s")
    console.answer(BOOT_PROMPT, str(partition.size))
    console.respond(PARTITION_MENU, "t")
    console.answer(BOOT_PROMPT, partition.fstype)
    console.respond(PARTITION_MENU, "q")
    console.respond(PARTITIONS_MENU, "q")


def _set_geometry(console: Console) -> None:
    console.respond(MODIFY_MENU, "g")
    console.respond(GEOMETRY_MENU, "s")
    console.answer(BOOT_PROMPT, str(config.LABEL_SECTORS_PER_TRACK))
    console.respond(GEOMETRY_MENU, "t")
    console.answer(BOOT_PROMPT, str(config.LABEL_TRACKS_PER_CYLINDER))
    # Quitting keeps the old sectors per cylinder unless this recomputes it.
    console.respond(GEOMETRY_MENU, "S")
    console.answer(BOOT_PROMPT, "")
    console.respond(GEOMETRY_MENU, "c")
    console.answer(BOOT_PROMPT, str(config.LABEL_CYLINDERS))
    console.respond(GEOMETRY_MENU, "q")


def write_label(console: Console) -> None:
    console.boot("ts0", TAPE_DISKLABEL)
    console.answer("Disk? ", STANDALONE_DISK)
    console.respond("Proceed? [y/n] ", "y")
    for key in "dDd":
        console.respond(TOP_MENU, key)

    console.respond(TOP_MENU, "m")
    console.respond(MODIFY_MENU, "m")
    console.respond(MISC_MENU, "l")
    console.answer("label [DEFAULT]: ", config.LABEL)
    console.respond(MISC_MENU, "q")
    _set_geometry(console)
    console.respond(MODIFY_MENU, "d")

    for partition in config.PARTITIONS:
        _set_partition(console, partition)

    console.respond(MODIFY_MENU, "q")
    for key in "wdq":
        console.respond(TOP_MENU, key)
    console.expect(BOOT_PROMPT)
    console.interrupt()


def restore_root(console: Console) -> None:
    console.boot("ts0", TAPE_MKFS)
    console.answer("file system: ", STANDALONE_DISK)
    for _ in range(MKFS_PROMPTS):
        console.answer(BOOT_PROMPT, "")
    console.expect("Exit called")

    console.answer(BOOT_PROMPT, TAPE_RESTOR)
    console.answer("Tape? ", TAPE_ROOT_DUMP)
    console.answer("Disk? ", STANDALONE_DISK)
    console.answer("Last chance before scribbling on disk.", "")
    console.expect(BOOT_PROMPT, LONG_TIMEOUT_SECONDS)
    console.interrupt()


def install_boot_block(console: Console) -> None:
    console.boot_to_single_user("ts0", DISK_KERNEL)
    console.shell(f"dd if=/mdec/rauboot of=/dev/r{config.ROOT.device} count=1")
    console.shell("sync")
    console.halt()


def _extract_tape_file(console: Console, file_number: int) -> None:
    console.shell("mt rew", timeout=LONG_TIMEOUT_SECONDS)
    console.shell(f"mt fsf {file_number}", timeout=LONG_TIMEOUT_SECONDS)
    console.shell(f"tar xpbf 20 {TAPE_DEVICE}", timeout=LONG_TIMEOUT_SECONDS)


def make_file_system(console: Console, device: str) -> None:
    """Makes a file system on device, such as ra0d, and marks it clean.

    newfs leaves it without the clean flag, and unmounting does not set it, so
    every boot's fsck -p would check all of it.  A full fsck sets it.
    """
    console.shell(f"newfs {device}", timeout=LONG_TIMEOUT_SECONDS)
    console.shell(
        f"fsck -t {config.FSCK_SCRATCH} /dev/r{device}", timeout=LONG_TIMEOUT_SECONDS
    )
    console.shell(f"rm -f {config.FSCK_SCRATCH}")


def build_usr(console: Console) -> None:
    usr = config.USR.device
    console.boot_to_single_user("rq0")
    console.shell(f"hostname {config.HOSTNAME}")
    console.set_clock()

    make_file_system(console, config.HOME.device)
    console.shell(f"mkdir {config.HOME.mount}")
    make_file_system(console, usr)
    console.shell(f"mount /dev/{usr} /usr")

    console.shell("cd /dev")
    console.shell("rm *mt*")
    console.shell("./MAKEDEV ts0")
    console.shell("rm -f swap")
    console.shell(f"ln /dev/{config.SWAP.device} swap")

    console.shell("cd /usr")
    _extract_tape_file(console, TAPE_FILE_USR)

    # The kernel sources are the tape file after /usr.
    console.shell("mkdir src")
    console.shell("cd src")
    console.shell(f"mt -f {TAPE_DEVICE} fsf", timeout=LONG_TIMEOUT_SECONDS)
    console.shell(f"tar xpbf 20 {TAPE_DEVICE}", timeout=LONG_TIMEOUT_SECONDS)

    console.shell("cd /")
    console.shell("chmod 755 / /usr /usr/src /usr/src/sys")
    console.shell("rm -f sys")
    console.shell("ln -s /usr/src/sys sys")

    console.shell(f"umount /dev/{usr}")
    console.shell(
        f"fsck /dev/r{usr}",
        replies=[("ENTER FILENAME: ", "/tmp/usrfsck")],
        timeout=LONG_TIMEOUT_SECONDS,
    )
    console.shell(f"mount /dev/{usr} /usr")

    console.write_file(
        "/etc/fstab", config.fstab().encode("ascii"), "root", "wheel", "0644"
    )
    # /etc/rc stops short of multiuser until rc.conf says it is configured.
    console.copy_local_file(
        DEFAULTS_DIR / "rc.conf", "/etc/rc.conf", "root", "wheel", "0644"
    )
    console.shell("sync")
    console.halt()


def check_root(console: Console) -> None:
    console.boot_to_single_user("rq0")
    console.shell(f"hostname {config.HOSTNAME}")
    console.set_clock()
    # Exits nonzero when it finds anything to report.
    console.shell(f"fsck /dev/{config.ROOT.device}", check=False)
    # A sync would write the old in-memory superblock over fsck's repairs.
    console.halt(sync=False)


def extract_usr_src(console: Console) -> None:
    console.boot_to_multiuser()
    console.shell(f"hostname {config.HOSTNAME}")
    console.set_clock()
    console.shell("cd /usr/src")
    _extract_tape_file(console, TAPE_FILE_USR_SRC)
    console.shell("sync")
    console.halt()


def carried_fixes() -> list[Path]:
    """Returns the carried fixes, in the order they run."""
    return sorted(CARRIED_DIR.glob("*.sh"))


def apply_carried_fixes(console: Console) -> None:
    console.boot_to_multiuser()
    console.shell(f"hostname {config.HOSTNAME}")
    console.set_clock()
    for fix in carried_fixes():
        console.copy_local_file(fix, CARRIED_SCRIPT, "root", "wheel", "0644")
        console.shell(f"sh {CARRIED_SCRIPT}")
    console.shell(f"rm -f {CARRIED_SCRIPT}")
    console.shell("sync")
    console.halt()


def install_kernel(console: Console, name: str, source_dir: Path) -> None:
    """Builds and installs the kernel configured by files in source_dir."""
    console.copy_local_file(
        source_dir / name, f"/sys/conf/{name}", "root", "wheel", "0644"
    )
    console.shell("cd /sys/conf")
    console.shell(f"./config {name}")
    console.shell(f"cd ../{name}")
    console.copy_local_file(
        source_dir / f"{name}.Makefile", "Makefile", "root", "wheel", "0644"
    )
    console.shell("make", timeout=LONG_TIMEOUT_SECONDS)
    console.shell("make install")


def install_automultiuser_boot(console: Console) -> None:
    """Rebuilds /boot to count down and boot multiuser from a cold start, as
    the distribution's setup document describes."""
    console.shell(f"cd {PDPSTAND_DIR}")
    console.shell(
        f"sed 's/^{AUTOMULTIUSER_OFF}/{AUTOMULTIUSER_ON}/' boot.c > {BOOT_SOURCE_COPY}"
    )
    console.shell(f"grep '^{AUTOMULTIUSER_ON}' {BOOT_SOURCE_COPY}")
    # cp keeps the owner and mode of the existing file.
    console.shell(f"cp {BOOT_SOURCE_COPY} boot.c")
    console.shell(f"rm {BOOT_SOURCE_COPY}")
    console.shell("make boot", timeout=LONG_TIMEOUT_SECONDS)
    console.shell("install -s -m 744 boot /")
    console.shell("make clean")


def build_default(console: Console) -> None:
    console.boot_to_multiuser()
    console.shell(f"hostname {config.HOSTNAME}")
    console.set_clock()

    console.shell("rm -f /*.core")
    console.shell("rm /disklabel")
    console.shell("rm /toyset")
    # The distribution's /etc/localtime is US/Central.  cp keeps the owner and
    # mode of the existing file.
    console.shell(f"cp /usr/share/zoneinfo/{TIME_ZONE} /etc/localtime")
    console.shell(f"date | grep ' {TIME_ZONE} '")

    # Keep the GENERIC kernel around.
    console.shell("cp -p /unix /genunix")
    install_kernel(console, "DEFAULT", DEFAULTS_DIR)
    install_automultiuser_boot(console)

    console.copy_local_file(
        DEFAULTS_DIR / "MAKEDEV.local", "/dev/MAKEDEV.local", "root", "wheel", "0555"
    )
    console.shell("cd /dev")
    for target in ("std", "pty", "local", "lp0"):
        console.shell(f"./MAKEDEV {target}")

    console.copy_local_file(
        DEFAULTS_DIR / "hosts", "/etc/hosts", "root", "wheel", "0644"
    )
    console.shell("mv /etc/inetd.conf /etc/inetd.conf.wrappers")
    console.shell("mv /etc/inetd.conf.nowrappers /etc/inetd.conf")

    console.shell("sync")
    console.halt()
