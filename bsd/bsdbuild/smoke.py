"""Boots the default image and logs in over telnet: smoke SIMULATOR DISK PORT."""

import argparse
import sys
from pathlib import Path

from bsdbuild import config
from bsdbuild.console import LOGIN_PROMPT, SHELL_PROMPT, ConsoleError, spawned

CONFIG = Path(__file__).parent.parent / "smoke.ini"
TELNET_HOST = "127.0.0.1"


def run(simulator: str, disk: Path, port: int) -> None:
    with spawned(simulator, [str(CONFIG), str(disk), str(port)]) as console:
        console.boot_to_multiuser()
        with spawned("telnet", [TELNET_HOST, str(port)]) as remote:
            remote.answer(LOGIN_PROMPT, "root")
            remote.expect(SHELL_PROMPT)
            remote.shell(f"test `hostname` = {config.HOSTNAME}")
        console.shell(f"disklabel {config.ROOT_DISK} | grep 'label: {config.LABEL}'")
        console.shell("sync")
        console.halt()
        console.quit()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("simulator")
    parser.add_argument("disk", type=Path)
    parser.add_argument("port", type=int)
    arguments = parser.parse_args()

    try:
        run(arguments.simulator, arguments.disk, arguments.port)
    except ConsoleError as error:
        print(f"smoke test failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
