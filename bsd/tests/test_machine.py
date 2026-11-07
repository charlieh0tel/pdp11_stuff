from bsdbuild.customize import CUSTOM_DIR
from bsdbuild.machine import host_names


def test_host_names_includes_names_and_aliases() -> None:
    assert host_names("10.0.0.1\tone.example.com one\n") == {"one.example.com", "one"}


def test_host_names_excludes_addresses_and_comments() -> None:
    text = "# 10.0.0.2 commented\n\n10.0.0.1 one # two\n"
    assert host_names(text) == {"one"}


def test_site_netstart_leaves_one_hostname_to_set() -> None:
    lines = (CUSTOM_DIR / "netstart").read_text().splitlines()
    assert [line for line in lines if line.startswith("hostname=")] == ["hostname="]
