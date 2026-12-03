import json
import urllib.error
from pathlib import Path

from fki import build, hub, npm, runtimes

FX = Path(__file__).parent / "fixtures"


def exts():
    return hub.parse_list((FX / "list.html").read_text())


def test_npm_kits_matched():
    pkgs = npm.packages(json.loads((FX / "npm_search.json").read_text()))
    found, unmatched = npm.match(pkgs, exts())
    bq = found["firebase/firestore-bigquery-export"]
    assert [k["kind"] for k in bq] == ["official"]
    alg = found["algolia/firestore-algolia-search"]
    assert alg[0]["name"] == "firestore-algolia-search-kit"
    assert alg[0]["kind"] == "third_party"
    # the SDK itself is not a kit
    assert all(p["name"] != "firebase" for p in unmatched)


def test_is_kit():
    assert npm.is_kit({"name": "@firebase-function-kits/x", "description": "", "keywords": []})
    assert not npm.is_kit({"name": "firebase-admin", "description": "Firebase admin SDK", "keywords": []})


def test_longest_id_wins():
    e = [{"ref": "a/bigquery-export", "extension_id": "bigquery-export"},
         {"ref": "b/firestore-bigquery-export", "extension_id": "firestore-bigquery-export"}]
    p = [{"name": "firestore-bigquery-export-kit", "description": "function kit", "keywords": [],
          "version": "1", "date": "", "url": ""}]
    found, _ = npm.match(p, e)
    assert list(found) == ["b/firestore-bigquery-export"]


def fake_fetcher(fail=()):
    pages = {
        hub.LIST_URL: (FX / "list.html").read_text(),
        hub.detail_url("firebase/firestore-bigquery-export"): (FX / "detail_bigquery.html").read_text(),
        hub.detail_url("algolia/firestore-algolia-search"): (FX / "detail_algolia.html").read_text(),
    }
    npm_body = (FX / "npm_search.json").read_text()

    def f(url, use_cache=True):
        if any(x in url for x in fail):
            raise OSError("boom")
        if url.startswith(npm.SEARCH):
            return npm_body
        if url == runtimes.URL:
            return (FX / "runtime_support.html").read_text()
        if url == npm.registry_url("@firebase-function-kits/delete-user-data"):
            return (FX / "npm_registry_dud.json").read_text()
        if url.startswith(npm.REGISTRY):
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        if url in pages:
            return pages[url]
        raise OSError("not in fixtures")
    return f


def test_run_writes_data(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "DATA", tmp_path)
    st = build.run(fetcher=fake_fetcher())
    assert st["extensions"] == 112
    out = json.loads((tmp_path / "extensions.json").read_text())
    by = {r["ref"]: r for r in out["extensions"]}
    assert by["firebase/firestore-bigquery-export"]["exit"] == "publisher_kit"
    assert by["algolia/firestore-algolia-search"]["exit"] == "third_party_kit"
    assert by["algolia/firestore-algolia-search"]["runtimes"] == ["nodejs22"]
    assert by["algolia/firestore-algolia-search"]["runtime"]["status"] in ("supported", "deprecated")
    assert by["firebase/delete-user-data"]["exit"] == "kit_preview"
    assert by["revenuecat/firestore-revenuecat-purchases"]["guides"][0]["type"] == "guide"
    assert out["runtime_calendar"]["read"] == "live"
    assert "by_runtime" in out["summary"]
    # pages missing from fixtures -> errors, not a crash
    assert st["ok"] is False and len(st["errors"]) == 110
    assert out["shutdown"] == "2027-03-31"


def test_list_failure_keeps_old_data(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "DATA", tmp_path)
    build.run(fetcher=fake_fetcher())
    before = (tmp_path / "extensions.json").read_text()
    st = build.run(fetcher=fake_fetcher(fail=("extensions.dev/extensions",)))
    assert st["ok"] is False and "hub list" in st["errors"][0]
    assert (tmp_path / "extensions.json").read_text() == before


def test_detail_failure_reuses_previous(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "DATA", tmp_path)
    build.run(fetcher=fake_fetcher())
    build.run(fetcher=fake_fetcher(fail=("firestore-algolia-search",)))
    by = {r["ref"]: r for r in json.loads((tmp_path / "extensions.json").read_text())["extensions"]}
    a = by["algolia/firestore-algolia-search"]
    assert a["stale"] is True and a["runtimes"] == ["nodejs22"]
    assert a["hub_kit"]["status"] == "none"


def test_exit_route_guide_and_none():
    base = {"hub_kit": {"status": "none"}, "kits": [], "guides": []}
    assert build.exit_route(base) == "none"
    assert build.exit_route({**base, "guides": [{"type": "guide", "url": "x"}]}) == "guide"
    assert build.exit_route({**base, "hub_kit": {"status": "unknown"}}) == "unknown"
