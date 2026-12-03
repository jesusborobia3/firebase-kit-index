import json
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path

from fki import events, site


def rec(ref, exit_="none", kits=None, rt="supported", installs=100):
    return {"ref": ref, "name": ref.split("/")[1], "publisher": ref.split("/")[0],
            "hub_url": f"https://extensions.dev/extensions/{ref}", "active_installs": installs,
            "exit": exit_, "kits": kits or [], "guides": [], "hub_kit": {"package": None},
            "functions_api": ["v1"], "version": "1.0.0", "released": "2026-07-01",
            "runtime": None if rt == "no_functions" else
            {"runtime": "nodejs20" if rt == "decommissioned" else "nodejs22", "status": rt,
             "deprecation": "2027-04-30", "decommission": "2026-10-30" if rt == "decommissioned" else "2027-10-31"}}


def kit(name, version="0.0.1", stage="preview", kind="official", d="2026-09-08"):
    return {"name": name, "version": version, "stage": stage, "kind": kind, "date": d,
            "url": f"https://www.npmjs.com/package/{name}", "next": "0.0.2-rc.1"}


def test_diff_new_kit_and_exit_change():
    old = rec("a/x")
    new = rec("a/x", "third_party_kit", [kit("x-kit", "1.0.0", "release", "third_party")])
    ev = events.diff(old, new, "2026-12-07")
    kinds = [e["kind"] for e in ev]
    assert kinds == ["new_kit", "exit_changed"]
    assert "a third party" in ev[0]["text"]
    assert "no replacement -> third-party kit" in ev[1]["text"]


def test_diff_kit_leaves_preview():
    old = rec("firebase/y", "kit_preview", [kit("@firebase-function-kits/y")])
    new = rec("firebase/y", "publisher_kit", [kit("@firebase-function-kits/y", "0.1.0", "release")])
    ev = events.diff(old, new, "2026-12-07")
    assert ev[0]["kind"] == "kit_released" and "left preview" in ev[0]["text"]
    assert ev[1]["kind"] == "exit_changed"


def test_diff_nothing_and_new_extension():
    r = rec("a/x", "kit_preview", [kit("k")])
    assert events.diff(r, r, "2026-12-07") == []
    assert events.diff(None, r, "2026-12-07") == []


def test_update_seeds_then_appends(tmp_path):
    p = tmp_path / "events.json"
    r1 = [rec("a/x"), rec("b/y", "kit_preview", [kit("ky", d="2026-09-01")])]
    log = events.update(p, {}, r1, "2026-12-03")
    assert len(log) == 1 and log[0]["date"] == "2026-09-01"
    prev = {r["ref"]: r for r in r1}
    r2 = [rec("a/x", "third_party_kit", [kit("kx", "1.0.0", "release", "third_party")]), r1[1]]
    log = events.update(p, prev, r2, "2026-12-07")
    assert [e["date"] for e in log] == ["2026-12-07", "2026-12-07", "2026-09-01"]
    assert json.loads(p.read_text()) == log


def test_publisher_kit_not_called_third_party():
    r = rec("revenuecat/p", "publisher_kit", [kit("@revenuecat/p", "1.0.0", "release", "third_party")])
    r["hub_kit"] = {"package": "@revenuecat/p"}
    assert "from the publisher" in events.seed([r])[0]["text"]


def test_site_build(tmp_path):
    recs = [rec("a/x", installs=500), rec("b/y", "kit_preview", [kit("ky")], installs=300),
            rec("c/z", "none", rt="decommissioned", installs=50), rec("d/w", rt="no_functions")]
    data = {"extensions": recs, "summary": {"active_installs": 850, "active_installs_with_route": 300,
            "by_exit": {"none": 3, "kit_preview": 1}, "by_runtime": {"supported": 2, "decommissioned": 1, "no_functions": 1}}}
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "extensions.json").write_text(json.dumps(data))
    (tmp_path / "data" / "status.json").write_text(json.dumps({"generated": "2026-12-03T00:00:00Z", "errors": []}))
    events.update(tmp_path / "data" / "events.json", {}, recs, "2026-12-03")
    out = site.build(tmp_path, date(2026, 12, 3))
    html = (out / "index.html").read_text()
    assert html.count("<tr data-exit=") == 4
    assert '<span class="big" id="days">118</span>' in html
    assert ">35%<" in html  # 300 / 850
    assert 'data-rt="decommissioned"' in html and "retired 2026-10-30" in html
    assert 'data-rt="no_functions"' in html
    assert 'value="unknown"' not in html  # no unknown rows, no checkbox
    items = ET.parse(out / "feed.xml").findall(".//item")
    assert len(items) == 1 and "ky" in items[0].find("title").text
    assert (out / "data" / "events.json").exists() and (out / ".nojekyll").exists()


def test_site_flags_errors(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "extensions.json").write_text(json.dumps({"extensions": [rec("a/x")], "summary": {}}))
    (tmp_path / "data" / "status.json").write_text(json.dumps({"errors": ["a/x: timeout"]}))
    html = (site.build(tmp_path, date(2026, 12, 3)) / "index.html").read_text()
    assert "1 read error(s)" in html


def test_real_data_builds(tmp_path):
    root = Path(__file__).resolve().parent.parent
    html = site.render_index(json.loads((root / "data" / "extensions.json").read_text()), {}, date(2026, 12, 3))
    assert html.count("<tr data-exit=") >= 100
