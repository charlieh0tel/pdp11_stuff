"""Names one machine's copy of the site image: machine NAME TAPE DISK.

It sets the machine's name and address, and where root's mail goes.
"""

import argparse
import sys
from pathlib import Path

from bsdbuild import config
from bsdbuild.console import ConsoleError, simulator
from bsdbuild.customize import CUSTOM_DIR

HOSTS_FILE = CUSTOM_DIR / "hosts"
NETSTART = "/etc/netstart"
NEW_NETSTART = "/tmp/netstart"
ALIASES = "/etc/aliases"
# Root's mail goes to this mailbox, tagged with the machine's name.
MAIL_USER = "ch"
MAIL_DOMAIN = "murgatroid.com"


def root_alias(name: str) -> str:
    """Returns the aliases(5) line that sends root's mail off the machine."""
    return f"root: {MAIL_USER}+{name}@{MAIL_DOMAIN}"


def host_addresses(hosts_text: str) -> dict[str, str]:
    """Maps every name and alias in the text of a hosts file to its address.

    The first line naming a host wins, as in the resolver.
    """
    addresses: dict[str, str] = {}
    for line in hosts_text.splitlines():
        fields = line.partition("#")[0].split()
        for name in fields[1:]:
            addresses.setdefault(name, fields[0])
    return addresses


def _set_identity(name: str, address: str, tape: Path, disk: Path) -> None:
    settings = {"hostname": name, "address": address}
    usr = config.USR.device
    with simulator(tape, disk) as console:
        # Single-user, because this image's netstart has no name to start with.
        console.boot_to_single_user("rq0")
        expressions = " ".join(
            f"-e 's/^{variable}=.*/{variable}={value}/'"
            for variable, value in settings.items()
        )
        console.shell(f"sed {expressions} {NETSTART} > {NEW_NETSTART}")
        for variable, value in settings.items():
            console.shell(f"grep '^{variable}={value}$' {NEW_NETSTART}")
        # cp keeps the owner and mode of the existing file.
        console.shell(f"cp {NEW_NETSTART} {NETSTART}")
        console.shell(f"rm {NEW_NETSTART}")
        console.shell(f"echo '{root_alias(name)}' >> {ALIASES}")
        # newaliases is on /usr.
        console.shell(f"mount /dev/{usr} /usr")
        console.shell("newaliases")
        console.shell(f"umount /dev/{usr}")
        console.shell("sync")
        console.halt()
        console.quit()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("tape", type=Path)
    parser.add_argument("disk", type=Path)
    arguments = parser.parse_args()

    address = host_addresses(HOSTS_FILE.read_text()).get(arguments.name)
    if address is None:
        print(f"{arguments.name} is not in {HOSTS_FILE}", file=sys.stderr)
        return 1

    try:
        _set_identity(arguments.name, address, arguments.tape, arguments.disk)
    except ConsoleError as error:
        print(f"naming {arguments.name} failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
