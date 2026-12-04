import re
from pathlib import Path

from bsdbuild import __main__ as build
from bsdbuild import steps

BSD_DIR = Path(__file__).parent.parent
CARRIED_NAME = re.compile(r"^\d{3}-[a-z0-9-]+\.sh$")


def _makefile_value(name: str) -> int:
    match = re.search(
        rf"^{name} := (\d+)$", (BSD_DIR / "Makefile").read_text(), re.MULTILINE
    )
    assert match, name
    return int(match.group(1))


def test_makefile_stages_match_the_steps() -> None:
    assert _makefile_value("DEFAULT_STAGE") == build.STEPS.index(steps.build_default)
    assert _makefile_value("SITE_STAGE") == build.SITE_STEP


def test_carried_fixes_run_before_the_default_kernel_build() -> None:
    assert build.STEPS.index(steps.apply_carried_fixes) < build.STEPS.index(
        steps.build_default
    )


def test_carried_fixes_are_numbered_and_name_their_upstream_report() -> None:
    fixes = steps.carried_fixes()
    assert fixes
    for fix in fixes:
        assert CARRIED_NAME.match(fix.name), fix.name
        assert "# Upstream: " in fix.read_text(), fix.name


def test_carried_fixes_run_in_name_order() -> None:
    names = [fix.name for fix in steps.carried_fixes()]
    assert names == sorted(names)
