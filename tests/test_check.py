import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from fki import check

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 3)

INDEX = {"extensions": [
    {"ref": "firebase/firestore-bigquery-export", "name": "Stream Firestore to BigQuery", "version": "0.3.3",
     "exit": "publisher_kit", "deprecated": False,
     "kits": [{"name": "@firebase-function-kits/firestore-bigquery-export", "version": "0.1.3",
               "url": "https://www.npmjs.com/package/@firebase-function-kits/firestore-bigquery-export"}],
     "runtime": {"runtime": "nodejs22", "status": "supported", "deprecation": "2027-04-30",
                 "decommission": "2027-10-31"}},
    {"ref": "stripe/firestore-stripe-payments", "name": "Run Payments with Stripe", "version": "0.3.4",
     "exit": "none", "deprecated": True, "kits": [], "guides": [],
     "runtime": {"runtime": "nodejs14", "status": "decommissioned", "deprecation": "2024-01-30",
                 "decommission": "2025-01-30"}},
    {"ref": "revenuecat/firestore-revenuecat-purchases", "name": "RevenueCat", "version": "1.0.0",
     "exit": "guide", "kits": [],
     "guides": [{"type": "guide", "url": "https://example.com/rc-guide"}],
     "runtime": {}},
]}


def project(tmp_path, exts, envs=(), sub="."):
    d = tmp_path / sub
    d.mkdir(parents=True, exist_ok=True)
    (d / "firebase.json").write_text(json.dumps({"hosting": {}, "extensions": exts}, indent=2))
    if envs:
        (d / "extensions").mkdir()
        for name in envs:
            (d / "extensions" / name).write_text("LOCATION=us-central1\n")
    return tmp_path


def by_inst(results):
    return {r["instance"]: r for r in results}


def test_parse_ref():
    assert check.parse_ref("firebase/firestore-send-email@0.1.34") == ("firebase", "firestore-send-email", "0.1.34")
    assert check.parse_ref("stripe/firestore-stripe-payments") == ("stripe", "firestore-stripe-payments", None)
    assert check.parse_ref("./extensions/my-ext") is None
    assert check.parse_ref("../local") is None
    assert check.parse_ref(42) is None


def test_scan_finds_instances_and_lines(tmp_path):
    project(tmp_path, {"bq": "firebase/firestore-bigquery-export@0.3.3",
                       "pay": "stripe/firestore-stripe-payments@0.3.0"}, envs=["bq.env", "pay.env.prod"])
    found = by_inst(check.scan(tmp_path))
    assert set(found) == {"bq", "pay"}
    text = (tmp_path / "firebase.json").read_text().splitlines()
    assert '"bq"' in text[found["bq"]["line"] - 1]
    assert '"pay"' in text[found["pay"]["line"] - 1]
    assert found["bq"]["env"] and found["pay"]["env"]


def test_assess_levels_and_messages(tmp_path):
    project(tmp_path, {"bq": "firebase/firestore-bigquery-export@0.3.3",
                       "pay": "stripe/firestore-stripe-payments@0.3.0",
                       "rc": "revenuecat/firestore-revenuecat-purchases",
                       "mine": "./my-ext",
                       "gone": "acme/not-on-hub@1.0.0"})
    res = by_inst(check.assess(check.scan(tmp_path), INDEX, TODAY))
    assert res["bq"]["level"] == "notice"
    assert "@firebase-function-kits/firestore-bigquery-export 0.1.3" in res["bq"]["message"]
    assert res["pay"]["level"] == "warning"
    msg = res["pay"]["message"]
    assert "Node.js 14" in msg and "cannot be redeployed" in msg
    assert "Pinned 0.3.0, latest on the Hub is 0.3.4" in msg
    assert "deprecated" in msg and "118 days" in msg
    assert res["rc"]["level"] == "notice" and "https://example.com/rc-guide" in res["rc"]["message"]
    assert res["mine"]["level"] == "notice" and "local" in res["mine"]["title"]
    assert res["gone"]["exit"] == "unknown" and res["gone"]["level"] == "notice"


def test_strict_turns_missing_exit_into_error(tmp_path):
    project(tmp_path, {"pay": "stripe/firestore-stripe-payments"})
    res = check.assess(check.scan(tmp_path), INDEX, TODAY, strict=True)
    assert res[0]["level"] == "error"


def test_orphan_env_and_bad_json(tmp_path):
    project(tmp_path, {"bq": "firebase/firestore-bigquery-export"}, envs=["bq.env", "old.env"])
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "firebase.json").write_text("{nope")
    res = check.assess(check.scan(tmp_path), INDEX, TODAY)
    orphan = [r for r in res if r.get("orphan_env")]
    assert len(orphan) == 1 and orphan[0]["instance"] == "old"
    assert any(r["title"] == "firebase.json could not be read" for r in res)


def test_skips_node_modules_and_exclude(tmp_path):
    project(tmp_path, {"bq": "firebase/firestore-bigquery-export"}, sub="node_modules/pkg")
    project(tmp_path, {"pay": "stripe/firestore-stripe-payments"}, sub="vendor/app")
    project(tmp_path, {"rc": "revenuecat/firestore-revenuecat-purchases"}, sub="app")
    names = {r["instance"] for r in check.scan(tmp_path, exclude=["vendor"])}
    assert names == {"rc"}


def test_annotations_escape_and_summary(tmp_path):
    project(tmp_path, {"pay": "stripe/firestore-stripe-payments"})
    res = check.assess(check.scan(tmp_path), INDEX, TODAY)
    line = check.annotations(res)[0]
    assert line.startswith("::warning file=firebase.json,line=")
    assert "title=pay%3A no replacement yet::" in line
    s = check.summary(res, TODAY)
    assert "118 days left" in s and "| `pay` |" in s and "0 with a replacement" in s
    assert "No extension instances" in check.summary([], TODAY)


def test_after_shutdown_wording(tmp_path):
    project(tmp_path, {"pay": "stripe/firestore-stripe-payments"})
    res = check.assess(check.scan(tmp_path), INDEX, date(2027, 4, 2))
    assert "days" not in res[0]["message"].split("Extensions shut down")[1]


def test_cli_runs_isolated_with_real_data(tmp_path):
    # Real data changes every week (Stripe Payments got a kit on 2026-12-14), so pick
    # one extension with a publisher kit and one with no way out from the current index.
    exts = json.loads((ROOT / "data" / "extensions.json").read_text())["extensions"]
    kit = next((e for e in exts if e["exit"] == "publisher_kit"), None)
    none = next((e for e in exts if e["exit"] == "none"), None)
    if not kit or not none:
        pytest.skip("the index no longer has both cases")
    project(tmp_path, {"kit": f"{kit['ref']}@{kit['version']}",
                       "none": f"{none['ref']}@{none['version']}"}, sub="web")
    out = tmp_path / "out.txt"
    env = {"GITHUB_OUTPUT": str(out), "PATH": "/usr/bin:/bin"}
    p = subprocess.run([sys.executable, "-I", str(ROOT / "fki" / "check.py"), str(tmp_path),
                        "--today", "2026-12-03"], capture_output=True, text=True, env=env)
    assert p.returncode == 0, p.stderr
    assert "::notice file=" in p.stdout and "web/firebase.json" in p.stdout
    assert "::warning" in p.stdout
    assert "found=2" in out.read_text()
    p = subprocess.run([sys.executable, "-I", str(ROOT / "fki" / "check.py"), str(tmp_path), "--strict"],
                       capture_output=True, text=True, env=env)
    assert p.returncode == 1 and "::error" in p.stdout
