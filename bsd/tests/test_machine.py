from bsdbuild.customize import CUSTOM_DIR
from bsdbuild.machine import HOSTS_FILE, forward_address, host_addresses

PER_MACHINE_SETTINGS = ("hostname=", "address=")


def test_host_addresses_maps_names_and_aliases() -> None:
    assert host_addresses("10.0.0.1\tone.example.com one\n") == {
        "one.example.com": "10.0.0.1",
        "one": "10.0.0.1",
    }


def test_host_addresses_skips_comments_and_blank_lines() -> None:
    text = "# 10.0.0.2 commented\n\n10.0.0.1 one # two\n"
    assert host_addresses(text) == {"one": "10.0.0.1"}


def test_host_addresses_first_line_wins() -> None:
    assert host_addresses("10.0.0.1 one\n10.0.0.2 one\n") == {"one": "10.0.0.1"}


def test_forward_address_tags_the_address_with_the_machine() -> None:
    assert forward_address("pdp1153") == "ch+pdp1153@murgatroid.com"


def test_site_hosts_has_both_machines() -> None:
    addresses = host_addresses(HOSTS_FILE.read_text())
    assert addresses["pdp1153"] == "10.0.0.53"
    assert addresses["pdp1183"] == "10.0.0.83"


def test_site_netstart_leaves_each_setting_empty_once() -> None:
    lines = (CUSTOM_DIR / "netstart").read_text().splitlines()
    for setting in PER_MACHINE_SETTINGS:
        assert [line for line in lines if line.startswith(setting)] == [setting]
