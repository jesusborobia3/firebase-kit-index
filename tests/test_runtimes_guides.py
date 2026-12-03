import json
from pathlib import Path

from fki import build, npm, runtimes

FX = Path(__file__).parent / "fixtures"


def test_calendar_parsed_matches_fallback():
    cal = runtimes.parse((FX / "runtime_support.html").read_text())
    # the Node.js 20 row has no </tr> on the live page; it must not take Node 18's dates
    assert cal["nodejs20"] == ("2026-04-30", "2026-10-30")
    assert cal["nodejs18"] == ("2025-04-30", "2025-10-30")
    assert cal["nodejs8"] == ("2020-06-05", "2021-02-01")  # "Feb 2021"
    assert cal == runtimes.FALLBACK


def test_calendar_without_node_rows_fails():
    try:
        runtimes.parse("<table><tr><td>x</td></tr></table>")
    except ValueError:
        return
    raise AssertionError("should fail")


def test_runtime_state():
    cal = runtimes.FALLBACK
    assert runtimes.state("nodejs20", cal, "2026-12-03")["status"] == "decommissioned"
    assert runtimes.state("nodejs22", cal, "2026-12-03")["status"] == "supported"
    assert runtimes.state("nodejs22", cal, "2027-05-01")["status"] == "deprecated"
    assert runtimes.state("nodejs99", cal, "2026-12-03")["status"] == "unknown"


def test_worst_runtime():
    cal = runtimes.FALLBACK
    w = runtimes.worst(["nodejs22", "nodejs16"], cal, "2026-12-03")
    assert w["runtime"] == "nodejs16" and w["decommission"] == "2025-01-30"
    assert runtimes.worst([], cal, "2026-12-03") is None


def test_registry_preview_kit():
    doc = json.loads((FX / "npm_registry_dud.json").read_text())
    k = npm.from_registry(doc)
    assert k["name"] == "@firebase-function-kits/delete-user-data"
    assert k["version"] == "0.0.1" and k["next"].startswith("0.0.2-rc")
    assert k["stage"] == "preview" and k["kind"] == "official"
    assert npm.from_registry({"error": "Not found"}) is None


def _rec(**kw):
    r = {"hub_kit": {"status": "none"}, "kits": [], "guides": []}
    r.update(kw)
    return r


def test_exit_routes():
    prev = {"kind": "official", "stage": "preview", "name": "@firebase-function-kits/x"}
    rel = {"kind": "official", "stage": "release", "name": "@firebase-function-kits/y"}
    third = {"kind": "third_party", "stage": "release", "name": "x-kit"}
    assert build.exit_route(_rec(kits=[rel])) == "publisher_kit"
    assert build.exit_route(_rec(kits=[prev, third])) == "kit_preview"
    assert build.exit_route(_rec(kits=[third])) == "third_party_kit"
    assert build.exit_route(_rec(guides=[{"type": "issue"}])) == "none"
    assert build.exit_route(_rec(guides=[{"type": "guide"}])) == "guide"
    assert build.exit_route(_rec(hub_kit={"status": "publisher_kit"})) == "publisher_kit"


def test_merge_kits_replaces_search_copy():
    s = [{"name": "@firebase-function-kits/x", "version": "0.0.1"}, {"name": "x-kit"}]
    p = {"name": "@firebase-function-kits/x", "version": "0.0.1", "next": "0.0.2-rc.1"}
    out = npm.merge_kits(s, p)
    assert out[0]["next"] == "0.0.2-rc.1" and len(out) == 2


def test_guides_file_is_valid():
    g = build.load_guides()
    assert g, "data/guides.json should not be empty"
    for ref, items in g.items():
        assert "/" in ref
        for it in items:
            assert it["type"] in ("guide", "issue")
            assert it["url"].startswith("https://") and it["checked"]
            if it["type"] == "guide":
                assert it.get("source", "").startswith("https://")
