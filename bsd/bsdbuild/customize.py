"""The site build step: configuration that the site's machines share."""

from pathlib import Path

from bsdbuild import config
from bsdbuild.console import Console
from bsdbuild.steps import install_kernel

CUSTOM_DIR = Path(__file__).parent.parent / "custom"
LABEL = "MURGATROID"
LABEL_FILE = "/tmp/label"
USER_NAME = "ch"
USER_HOME = f"{config.HOME.mount}/{USER_NAME}"
USER_GROUP = "staff"
# tcsh is the image's only shell with line editing.
USER_SHELL = "/bin/tcsh"
# The user's dot files, installed in USER_HOME.
DOT_FILES_DIR = CUSTOM_DIR / "home" / USER_NAME
HASH_SOURCE = "/tmp/hash.c"
HASH_PROGRAM = "/tmp/hash"
ALIASES = "/etc/aliases"
ZONE_SOURCE = "/tmp/pacific"
ZONE_DIR = "/tmp/zoneinfo"
# The zone that custom/pacific names, and a change it makes, as zdump shows it.
ZONE = "US/Pacific"
ZONE_CHECK = "Sun Mar  8 03:00:00 2026 PDT"


def user_entry(password_hash: str) -> str:
    """Returns the user's line in master.passwd format."""
    return (
        f"{USER_NAME}:{password_hash}:100:10::0:0:"
        f"Christopher Hoover,,,:{USER_HOME}:{USER_SHELL}"
    )


def _add_user(console: Console) -> None:
    # FTP needs a password, and passwd(1) rejects one this short, so the guest
    # hashes it.  The login name is both the password and the 2-character salt.
    console.shell(
        f"""echo 'main(){{puts(crypt("{USER_NAME}","{USER_NAME}"));}}' """
        f"> {HASH_SOURCE}"
    )
    console.shell(f"cc -o {HASH_PROGRAM} {HASH_SOURCE}")
    # chpass updates master.passwd, passwd and the hashed database together.
    console.shell(f'chpass -a "{user_entry(f"`{HASH_PROGRAM}`")}"')
    console.shell(f"rm {HASH_PROGRAM} {HASH_SOURCE}")
    console.shell(f"mkdir {USER_HOME}")
    console.shell(f"chown {USER_NAME} {USER_HOME}")
    for dot_file in sorted(DOT_FILES_DIR.iterdir()):
        console.copy_local_file(
            dot_file, f"{USER_HOME}/{dot_file.name}", USER_NAME, USER_GROUP, "0644"
        )
    # Root's mail goes to the user, whose .forward the machine step writes.
    console.shell(f"echo 'root: {USER_NAME}' >> {ALIASES}")
    console.shell("newaliases")


def _set_time_zone(console: Console) -> None:
    console.copy_local_file(
        CUSTOM_DIR / "pacific", ZONE_SOURCE, "root", "wheel", "0644"
    )
    console.shell(f"zic -d {ZONE_DIR} {ZONE_SOURCE}")
    console.shell(f"zdump -v {ZONE_DIR}/{ZONE} | grep '{ZONE_CHECK}'")
    # cp keeps the owner and mode of the existing file.
    console.shell(f"cp {ZONE_DIR}/{ZONE} /etc/localtime")
    console.shell(f"rm -r {ZONE_SOURCE} {ZONE_DIR}")


def _relabel_disk(console: Console) -> None:
    console.shell(f"disklabel {config.ROOT_DISK} > {LABEL_FILE}")
    console.shell(f"sed 's/^label: .*/label: {LABEL}/' {LABEL_FILE} > {LABEL_FILE}.new")
    console.shell(f"disklabel -R {config.ROOT_DISK} {LABEL_FILE}.new")
    console.shell(f"rm {LABEL_FILE} {LABEL_FILE}.new")


def customize(console: Console) -> None:
    console.boot_to_single_user("rq0")
    # The disk is busy once the system is multiuser.
    _relabel_disk(console)
    console.continue_to_multiuser()

    console.set_clock()
    # Before the kernel build, which stamps the kernel with the local time.
    _set_time_zone(console)

    install_kernel(console, "MURGATROID", CUSTOM_DIR)
    console.copy_local_file(CUSTOM_DIR / "dtab", "/etc/dtab", "root", "wheel", "0644")

    console.copy_local_file(CUSTOM_DIR / "rc", "/etc/rc", "root", "wheel", "0644")
    console.copy_local_file(
        CUSTOM_DIR / "rc.local", "/etc/rc.local", "root", "wheel", "0755"
    )

    for name in (
        "hosts",
        "hosts.allow",
        "networks",
        "netstart",
        "ntp.conf",
        "resolv.conf",
        "sendmail.cf",
    ):
        console.copy_local_file(
            CUSTOM_DIR / name, f"/etc/{name}", "root", "wheel", "0644"
        )
    console.write_file("/etc/hosts.equiv", b"", "root", "wheel", "0600")

    console.copy_local_file(CUSTOM_DIR / "ttys", "/etc/ttys", "root", "wheel", "0644")

    _add_user(console)

    console.shell("sync")
    console.halt()
