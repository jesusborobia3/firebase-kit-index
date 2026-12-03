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
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from . import events, hub, npm, runtimes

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


GUIDES = DATA / "guides.json"


def load_guides(path: Path | None = None) -> dict:
    """Hand-kept links per extension ref: publisher guides and tracking issues."""
    f = path or GUIDES
    if not f.exists():
        return {}
    raw = json.loads(f.read_text())
    return {k: v for k, v in raw.items() if not k.startswith("_")}


def exit_route(rec: dict) -> str:
    """One word for the table: what to do before the shutdown."""
    kits = rec.get("kits") or []
    official = [k for k in kits if k["kind"] == "official"]
    if rec["hub_kit"]["status"] == "publisher_kit" or any(k.get("stage") != "preview" for k in official):
        return "publisher_kit"
    if official:
        return "kit_preview"
    if any(k["kind"] == "third_party" for k in kits):
        return "third_party_kit"
    if any(g.get("type") == "guide" for g in rec.get("guides") or []):
        return "guide"
    if rec["hub_kit"]["status"] == "none":
        return "none"
    return "unknown"


def merge(summary: dict, detail: dict | None, kits: list[dict], previous: dict | None,
          guides: list[dict] | None = None, calendar: dict | None = None, today: str = "") -> dict:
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
    rec["guides"] = guides or []
    rec["runtime"] = runtimes.worst(rec.get("runtimes") or [], calendar or runtimes.FALLBACK,
                                    today or datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    rec["exit"] = exit_route(rec)
    return rec


def summarize(records: list[dict]) -> dict:
    counts: dict[str, int] = {}
    for r in records:
        counts[r["exit"]] = counts.get(r["exit"], 0) + 1
    installs = sum(r.get("active_installs") or 0 for r in records)
    covered = sum((r.get("active_installs") or 0) for r in records
                  if r["exit"] in ("publisher_kit", "kit_preview", "third_party_kit", "guide"))
    rt: dict[str, int] = {}
    for r in records:
        k = (r.get("runtime") or {}).get("status", "no_functions")
        rt[k] = rt.get(k, 0) + 1
    blocked = sum((r.get("active_installs") or 0) for r in records
                  if (r.get("runtime") or {}).get("status") == "decommissioned")
    return {"extensions": len(records), "by_exit": dict(sorted(counts.items())),
            "active_installs": installs, "active_installs_with_route": covered,
            "by_runtime": dict(sorted(rt.items())), "active_installs_on_decommissioned_runtime": blocked}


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

    for s in summaries:
        if s.get("publisher_id") not in npm.PROBE_PUBLISHERS:
            continue
        name = npm.OFFICIAL_SCOPE + s["extension_id"]
        try:
            probed = npm.from_registry(json.loads(fetcher(npm.registry_url(name), use_cache)))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                errors.append(f"npm {name}: {e}")
            continue
        except Exception as e:
            errors.append(f"npm {name}: {e}")
            continue
        kits_by_ref[s["ref"]] = npm.merge_kits(kits_by_ref.get(s["ref"], []), probed)

    calendar, calendar_source = runtimes.FALLBACK, "fallback"
    try:
        calendar, calendar_source = runtimes.parse(fetcher(runtimes.URL, use_cache)), "live"
    except Exception as e:
        errors.append(f"runtime calendar: {e} (using the copy of 2026-12-03)")
    guides = load_guides()
    today = now[:10]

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
        records.append(merge(s, detail, kits, prev, guides.get(s["ref"]), calendar, today))
    records.sort(key=lambda r: (-(r.get("active_installs") or 0), r["ref"]))

    DATA.mkdir(exist_ok=True)
    out = {"generated": now, "shutdown": SHUTDOWN, "source": hub.LIST_URL,
           "runtime_calendar": {"source": runtimes.URL, "read": calendar_source,
                                 "dates": {k: list(v) for k, v in sorted(calendar.items()) if k.startswith("nodejs")}},
           "summary": summarize(records), "extensions": records,
           "unmatched_kits": unmatched}
    (DATA / "extensions.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    if not limit:  # a partial run would log every missing kit as news next time
        events.update(DATA / "events.json", previous, records, today)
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
