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
            found.setdefault(ref, []).append({**p, "kind": kind})
    return found, unmatched
