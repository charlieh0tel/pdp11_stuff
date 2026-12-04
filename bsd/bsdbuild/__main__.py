"""Runs one build step: python -m bsdbuild SIMULATOR STEP TAPE DISK [HOME].

The site step, alone, takes HOME, the site machines' blank home disk.
"""

import argparse
import sys
from pathlib import Path

from bsdbuild import config, steps
from bsdbuild.console import ConsoleError, create_blank_disk, simulator
from bsdbuild.customize import customize

# Build steps in order; a step's number is its index.
STEPS = (
    steps.write_label,
    steps.restore_root,
    steps.install_boot_block,
    steps.build_usr,
    steps.check_root,
    steps.extract_usr_src,
    steps.apply_carried_fixes,
    steps.build_default,
    customize,
)
FIRST_STEP = 0
SITE_STEP = STEPS.index(customize)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("simulator")
    parser.add_argument("step", type=int, choices=range(len(STEPS)))
    parser.add_argument("tape", type=Path)
    parser.add_argument("disk", type=Path)
    parser.add_argument("home", type=Path, nargs="?")
    arguments = parser.parse_args()
    if (arguments.home is not None) != (arguments.step == SITE_STEP):
        parser.error(f"HOME is for step {SITE_STEP} alone, and required there")

    if arguments.step == FIRST_STEP:
        create_blank_disk(arguments.disk, config.DISK_BYTES)
    if arguments.home is not None:
        create_blank_disk(arguments.home, config.HOME_DISK_BYTES)

    try:
        with simulator(arguments.simulator, arguments.tape, arguments.disk) as console:
            if arguments.home is not None:
                console.attach_disk(
                    config.HOME_DISK_UNIT, config.HOME_DISK_SECTORS, arguments.home
                )
            STEPS[arguments.step](console)
            console.quit()
    except ConsoleError as error:
        print(f"step {arguments.step} failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
