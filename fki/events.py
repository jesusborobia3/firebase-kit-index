"""Change log for the RSS feed: data/events.json.

One event each time, compared with the previous build:
  new_kit       a kit for an extension shows up (npm or the Hub notice)
  kit_released  a kit leaves preview (0.0.x -> a real release) or its version changes
  exit_changed  the extension's exit route changes (e.g. none -> third_party_kit)

The first time (no events.json yet) the log is seeded with every kit
already known, dated by its npm publish date, so the feed is not empty.
"""
from __future__ import annotations

import json
from pathlib import Path

KEEP = 300
LABEL = {
    "publisher_kit": "publisher kit",
    "kit_preview": "kit in preview",
    "third_party_kit": "third-party kit",
    "guide": "migration guide",
    "none": "no replacement",
    "unknown": "unknown",
}


def _kits(rec: dict | None) -> dict:
    return {k["name"]: k for k in (rec or {}).get("kits") or []}


def _who(rec: dict, k: dict) -> str:
    if k.get("stage") == "preview":
        return "Google (preview)"
    if k["kind"] == "official" or k["name"] == (rec.get("hub_kit") or {}).get("package"):
        return "the publisher"
    return "a third party"


def _ev(date: str, kind: str, rec: dict, text: str, url: str) -> dict:
    return {"date": date, "kind": kind, "ref": rec["ref"], "name": rec.get("name") or rec["ref"],
            "text": text, "url": url}


def diff(prev: dict | None, rec: dict, today: str) -> list[dict]:
    """Events for one extension between the previous record and the new one."""
    out: list[dict] = []
    if prev is None:
        return out  # new on the Hub: no kit news yet, shown in the table
    old, new = _kits(prev), _kits(rec)
    for name, k in new.items():
        url = k.get("url") or rec.get("hub_url", "")
        if name not in old:
            who = _who(rec, k)
            out.append(_ev(today, "new_kit", rec,
                           f"New kit for {rec.get('name')}: {name} {k.get('version', '')} from {who}.", url))
        else:
            o = old[name]
            if o.get("stage") == "preview" and k.get("stage") != "preview":
                out.append(_ev(today, "kit_released", rec,
                               f"{name} left preview: {o.get('version')} -> {k.get('version')}.", url))
            elif o.get("version") != k.get("version"):
                out.append(_ev(today, "kit_released", rec,
                               f"{name} updated: {o.get('version')} -> {k.get('version')}.", url))
    if prev.get("exit") and prev.get("exit") != rec.get("exit"):
        out.append(_ev(today, "exit_changed", rec,
                       f"{rec.get('name')}: {LABEL.get(prev['exit'], prev['exit'])} -> "
                       f"{LABEL.get(rec['exit'], rec['exit'])}.", rec.get("hub_url", "")))
    return out


def seed(records: list[dict]) -> list[dict]:
    out = []
    for rec in records:
        for k in rec.get("kits") or []:
            who = _who(rec, k)
            out.append(_ev(k.get("date") or "", "new_kit", rec,
                           f"Kit for {rec.get('name')}: {k['name']} {k.get('version', '')} from {who}.",
                           k.get("url") or rec.get("hub_url", "")))
    return out


def update(path: Path, previous: dict, records: list[dict], today: str) -> list[dict]:
    """Append today's events to path (or seed it) and return the full log, newest first."""
    if path.exists():
        log = json.loads(path.read_text())
        for rec in records:
            log += diff(previous.get(rec["ref"]), rec, today)
    else:
        log = seed(records)
    log.sort(key=lambda e: (e["date"], e["ref"], e["text"]), reverse=True)
    log = log[:KEEP]
    path.write_text(json.dumps(log, indent=1, ensure_ascii=False) + "\n")
    return log
