from pathlib import Path

import pytest

from fki import hub

FX = Path(__file__).parent / "fixtures"


def page(name):
    return (FX / name).read_text()


def test_list_has_all_extensions():
    items = hub.parse_list(page("list.html"))
    assert len(items) == 112
    refs = {i["ref"] for i in items}
    assert "firebase/firestore-bigquery-export" in refs
    first = items[0]
    assert first["publisher_id"] and first["extension_id"]
    assert first["ref"] == f"{first['publisher_id']}/{first['extension_id']}"


def test_list_installs_are_ints():
    items = hub.parse_list(page("list.html"))
    algolia = next(i for i in items if i["ref"] == "algolia/firestore-algolia-search")
    assert algolia["active_installs"] == 36700
    assert algolia["verified"] is True
    assert algolia["repo"] == "https://github.com/algolia/firestore-algolia-search"


def test_publisher_kit_detected():
    kit = hub.parse_kit(page("detail_bigquery.html"))
    assert kit["status"] == "publisher_kit"
    assert kit["package"] == "@firebase-function-kits/firestore-bigquery-export"


def test_no_publisher_kit_detected():
    kit = hub.parse_kit(page("detail_algolia.html"))
    assert kit["status"] == "none"
    assert kit["package"] is None
    assert "March 31st" in kit["text"]


def test_kit_unknown_when_sentence_missing():
    assert hub.parse_kit("<html><p>Hello</p></html>")["status"] == "unknown"


def test_detail_runtime_and_source():
    d = hub.parse_detail(page("detail_algolia.html"), "algolia/firestore-algolia-search")
    assert d["version"] == "1.3.0"
    assert d["runtimes"] == ["nodejs22"]
    assert d["functions_api"] == ["v1"]
    assert d["source"].startswith("https://github.com/algolia/firestore-algolia-search/tree/")
    assert d["released"] == "2026-06-25"


def test_detail_bigquery():
    d = hub.parse_detail(page("detail_bigquery.html"), "firebase/firestore-bigquery-export")
    assert d["version"] == "0.3.3"
    assert d["runtimes"] == ["nodejs22"]


def test_format_errors():
    with pytest.raises(hub.HubFormatError):
        hub.parse_state("<html></html>")
    with pytest.raises(hub.HubFormatError):
        hub.parse_detail(page("detail_algolia.html"), "nobody/nothing")
