"""Build data/extensions.json and data/status.json.

    python -m fki.build [--limit N] [--no-cache]

Pauses between Hub requests and keeps a local HTML cache (.cache/,
not committed, 20 h). If a source fails, the previous record is kept
and the failure is written to status.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from . import hub, npm

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = ROOT / ".cache"
UA = "firebase-kit-index/0.1 (+https://github.com/jesusborobia3/firebase-kit-index)"
SHUTDOWN = "2027-03-31"
PAUSE_S = 1.5
CACHE_H = 20


def fetch(url: str, use_cache: bool = True, timeout: int = 30) -> str:
    CACHE.mkdir(exist_ok=True)
    f = CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".txt")
    if use_cache and f.exists() and time.time() - f.stat().st_mtime < CACHE_H * 3600:
        return f.read_text()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read().decode("utf-8", "replace")
    f.write_text(body)
    time.sleep(PAUSE_S)
    return body


def exit_route(rec: dict) -> str:
    """One word for the table: what to do before the shutdown."""
    kits = rec.get("kits") or []
    if rec["hub_kit"]["status"] == "publisher_kit" or any(k["kind"] == "official" for k in kits):
        return "publisher_kit"
    if any(k["kind"] == "third_party" for k in kits):
        return "third_party_kit"
    if rec.get("guides"):
        return "guide"
    if rec["hub_kit"]["status"] == "none":
        return "none"
    return "unknown"


def merge(summary: dict, detail: dict | None, kits: list[dict], previous: dict | None) -> dict:
    rec = dict(summary)
    if detail is None and previous:
        for k in ("released", "source", "runtimes", "functions_api", "billing_required", "license", "hub_kit"):
            rec[k] = previous.get(k)
        rec["stale"] = True
    elif detail is None:
        rec.update(released="", source="", runtimes=[], functions_api=[], billing_required=None,
                   license="", hub_kit={"status": "unknown", "package": None, "text": ""})
        rec["stale"] = True
    else:
        rec.update({k: detail[k] for k in ("released", "source", "runtimes", "functions_api", "billing_required", "license")})
        rec["hub_kit"] = {k: v for k, v in detail["kit"].items() if k != "links"}
        rec["stale"] = False
    rec["hub_url"] = hub.detail_url(rec["ref"])
    rec["kits"] = kits
    rec["guides"] = (previous or {}).get("guides", [])
    rec["exit"] = exit_route(rec)
    return rec


def summarize(records: list[dict]) -> dict:
    counts: dict[str, int] = {}
    for r in records:
        counts[r["exit"]] = counts.get(r["exit"], 0) + 1
    installs = sum(r.get("active_installs") or 0 for r in records)
    covered = sum((r.get("active_installs") or 0) for r in records if r["exit"] in ("publisher_kit", "third_party_kit", "guide"))
    return {"extensions": len(records), "by_exit": dict(sorted(counts.items())),
            "active_installs": installs, "active_installs_with_route": covered}


def load_previous() -> dict:
    f = DATA / "extensions.json"
    if not f.exists():
        return {}
    return {r["ref"]: r for r in json.loads(f.read_text())["extensions"]}


def run(limit: int | None = None, use_cache: bool = True, fetcher=fetch) -> dict:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    previous = load_previous()
    errors: list[str] = []
    try:
        summaries = hub.parse_list(fetcher(hub.LIST_URL, use_cache))
    except Exception as e:  # keep the old data
        status = {"generated": now, "ok": False, "errors": [f"hub list: {e}"]}
        DATA.mkdir(exist_ok=True)
        (DATA / "status.json").write_text(json.dumps(status, indent=2) + "\n")
        return status
    if limit:
        summaries = summaries[:limit]

    pkgs: list[dict] = []
    npm_ok = True
    for q in npm.QUERIES:
        try:
            pkgs += npm.packages(json.loads(fetcher(npm.search_url(q), use_cache)))
        except Exception as e:
            npm_ok = False
            errors.append(f"npm '{q}': {e}")
    kits_by_ref, unmatched = npm.match(pkgs, summaries)

    records = []
    for s in summaries:
        prev = previous.get(s["ref"])
        detail = None
        try:
            detail = hub.parse_detail(fetcher(hub.detail_url(s["ref"]), use_cache), s["ref"])
        except Exception as e:
            errors.append(f"{s['ref']}: {e}")
        kits = kits_by_ref.get(s["ref"], [])
        if not npm_ok and prev:
            kits = prev.get("kits", [])
        records.append(merge(s, detail, kits, prev))
    records.sort(key=lambda r: (-(r.get("active_installs") or 0), r["ref"]))

    DATA.mkdir(exist_ok=True)
    out = {"generated": now, "shutdown": SHUTDOWN, "source": hub.LIST_URL,
           "summary": summarize(records), "extensions": records,
           "unmatched_kits": unmatched}
    (DATA / "extensions.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    status = {"generated": now, "ok": not errors, "errors": errors, **out["summary"]}
    (DATA / "status.json").write_text(json.dumps(status, indent=2) + "\n")
    return status


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--no-cache", action="store_true")
    a = ap.parse_args(argv)
    st = run(a.limit, not a.no_cache)
    print(json.dumps({k: v for k, v in st.items() if k != "errors"}, indent=2))
    for e in st.get("errors", [])[:20]:
        print("ERROR", e, file=sys.stderr)
    return 0 if st.get("extensions") else 1


if __name__ == "__main__":
    sys.exit(main())
