"""Find function kits on npm.

Two kinds:
- official: packages in the @firebase-function-kits scope;
- third party: packages that call themselves a (Firebase) function kit.
Third-party matches are candidates: they are listed with their npm page
and flagged as not checked by Google or by this index.
"""
from __future__ import annotations

import re
import urllib.parse

REGISTRY = "https://registry.npmjs.org"
# Google publishes its kits under @firebase-function-kits/<extension id>,
# but npm search does not return most of them (0.0.1 placeholders with the
# real code on the `next` tag). For these publishers we ask the registry
# for each extension id directly.
PROBE_PUBLISHERS = ("firebase", "googlecloud")

SEARCH = "https://registry.npmjs.org/-/v1/search"
OFFICIAL_SCOPE = "@firebase-function-kits/"
QUERIES = ["firebase function kit", "keywords:firebase-function-kit", "firebase extension replacement"]

_KIT_WORDS = re.compile(r"function[- ]kit|extension replacement|replacement for the .*extension", re.I)


def search_url(text: str, size: int = 250) -> str:
    return f"{SEARCH}?{urllib.parse.urlencode({'text': text, 'size': size})}"


def packages(search_json: dict) -> list[dict]:
    out = []
    for o in search_json.get("objects") or []:
        p = o.get("package") or {}
        out.append(
            {
                "name": p.get("name", ""),
                "version": p.get("version", ""),
                "description": p.get("description") or "",
                "date": (p.get("date") or "")[:10],
                "keywords": p.get("keywords") or [],
                "url": f"https://www.npmjs.com/package/{p.get('name', '')}",
            }
        )
    return out


def is_kit(pkg: dict) -> bool:
    if pkg["name"].startswith(OFFICIAL_SCOPE):
        return True
    hay = " ".join([pkg["description"], " ".join(pkg["keywords"])])
    return bool(_KIT_WORDS.search(hay))


def match(pkgs: list[dict], extensions: list[dict]) -> tuple[dict, list[dict]]:
    """Map extension ref -> list of kit packages; return also unmatched kits.

    A package matches an extension when the extension id appears in the
    package name (longest id wins, so `firestore-bigquery-export` beats
    `bigquery-export`).
    """
    ids = sorted({e["extension_id"] for e in extensions}, key=len, reverse=True)
    by_id: dict[str, list[str]] = {}
    for e in extensions:
        by_id.setdefault(e["extension_id"], []).append(e["ref"])
    found: dict[str, list[dict]] = {}
    unmatched = []
    seen = set()
    for p in pkgs:
        if p["name"] in seen or not is_kit(p):
            continue
        seen.add(p["name"])
        bare = p["name"].split("/")[-1].lower()
        hit = next((i for i in ids if i in bare), None)
        if hit is None:
            unmatched.append(p)
            continue
        kind = "official" if p["name"].startswith(OFFICIAL_SCOPE) else "third_party"
        for ref in by_id[hit]:
            found.setdefault(ref, []).append({**p, "kind": kind, "stage": stage(p["version"], None)})
    return found, unmatched


def registry_url(name: str) -> str:
    return f"{REGISTRY}/{name.replace('/', '%2F')}"


def stage(latest: str, nxt: str | None) -> str:
    """'release' once `latest` leaves 0.0.x; before that the kit is a preview."""
    return "preview" if latest.startswith("0.0.") else "release"


def from_registry(doc: dict) -> dict | None:
    """Package record from a registry document (None if it has no versions)."""
    tags = doc.get("dist-tags") or {}
    latest = tags.get("latest")
    if not latest or doc.get("error"):
        return None
    nxt = tags.get("next")
    times = doc.get("time") or {}
    newest = nxt if nxt and times.get(nxt, "") > times.get(latest, "") else latest
    ver = (doc.get("versions") or {}).get(newest) or {}
    name = doc.get("name", "")
    return {
        "name": name,
        "version": latest,
        "next": nxt,
        "description": ver.get("description") or doc.get("description") or "",
        "date": (times.get(newest) or "")[:10],
        "keywords": ver.get("keywords") or [],
        "url": f"https://www.npmjs.com/package/{name}",
        "kind": "official" if name.startswith(OFFICIAL_SCOPE) else "third_party",
        "stage": stage(latest, nxt),
    }


def merge_kits(found: list[dict], probed: dict | None) -> list[dict]:
    """Add or refresh the probed official package in a kit list."""
    if not probed:
        return found
    out = [k for k in found if k["name"] != probed["name"]]
    return [probed] + out
