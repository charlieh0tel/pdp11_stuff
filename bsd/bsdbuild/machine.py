"""Names one machine's copy of the site image: machine NAME TAPE DISK."""

import argparse
import sys
from pathlib import Path

from bsdbuild.console import ConsoleError, simulator
from bsdbuild.customize import CUSTOM_DIR

HOSTS_FILE = CUSTOM_DIR / "hosts"
NETSTART = "/etc/netstart"
NEW_NETSTART = "/tmp/netstart"


def host_names(hosts_text: str) -> set[str]:
    """Returns every name and alias in the text of a hosts file."""
    names: set[str] = set()
    for line in hosts_text.splitlines():
        fields = line.partition("#")[0].split()
        names.update(fields[1:])
    return names


def _set_name(name: str, tape: Path, disk: Path) -> None:
    with simulator(tape, disk) as console:
        # Single-user, because this image's netstart has no name to start with.
        console.boot_to_single_user("rq0")
        console.shell(
            f"sed 's/^hostname=.*/hostname={name}/' {NETSTART} > {NEW_NETSTART}"
        )
        console.shell(f"grep '^hostname={name}$' {NEW_NETSTART}")
        # cp keeps the owner and mode of the existing file.
        console.shell(f"cp {NEW_NETSTART} {NETSTART}")
        console.shell(f"rm {NEW_NETSTART}")
        console.shell("sync")
        console.halt()
        console.quit()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("tape", type=Path)
    parser.add_argument("disk", type=Path)
    arguments = parser.parse_args()

    # netstart looks its own name up to configure the interface.
    if arguments.name not in host_names(HOSTS_FILE.read_text()):
        print(f"{arguments.name} is not in {HOSTS_FILE}", file=sys.stderr)
        return 1

    try:
        _set_name(arguments.name, arguments.tape, arguments.disk)
    except ConsoleError as error:
        print(f"naming {arguments.name} failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
