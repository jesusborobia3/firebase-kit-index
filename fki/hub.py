"""Read the Firebase Extensions Hub (extensions.dev).

The Hub is an Angular SSR app: every page embeds its data in
<script id="serverApp-state" type="application/json"> with the
Angular transfer-state escaping (&q; for ", etc.). The kit sentence
("A function kit replacement, <pkg>, ..." / "No publisher authored
function kit replacement ...") is only in the rendered HTML.
"""
from __future__ import annotations

import html as htmllib
import json
import re

BASE = "https://extensions.dev"
LIST_URL = f"{BASE}/extensions"

_STATE_RE = re.compile(
    r'<script id="serverApp-state" type="application/json">(.*?)</script>', re.S
)
_ESCAPES = [("&q;", '"'), ("&s;", "'"), ("&l;", "<"), ("&g;", ">"), ("&a;", "&")]


class HubFormatError(ValueError):
    """The page no longer looks like what we parse."""


def detail_url(ref: str) -> str:
    return f"{BASE}/extensions/{ref}"


def parse_state(page: str) -> dict:
    m = _STATE_RE.search(page)
    if not m:
        raise HubFormatError("serverApp-state not found")
    s = m.group(1)
    for a, b in _ESCAPES:
        s = s.replace(a, b)
    try:
        return json.loads(s)
    except json.JSONDecodeError as e:  # pragma: no cover - defensive
        raise HubFormatError(f"bad transfer state: {e}") from e


def parse_list(page: str) -> list[dict]:
    """Return the extension summaries of the Hub list page."""
    state = parse_state(page)
    items = state.get("extension-summaries")
    if not isinstance(items, list) or not items:
        raise HubFormatError("extension-summaries missing or empty")
    out = []
    for it in items:
        out.append(
            {
                "ref": it["ref"],
                "publisher_id": it["publisherId"],
                "extension_id": it["extensionId"],
                "name": it.get("name", ""),
                "publisher": (it.get("publisher") or {}).get("name", ""),
                "description": it.get("description", ""),
                "active_installs": _int(it.get("activeInstallCount")),
                "verified": bool(it.get("isVerified")),
                "deprecated": bool(it.get("isDeprecated")),
                "repo": it.get("repoUri") or "",
                "version": it.get("latestApprovedVersion") or "",
                "tags": it.get("tags") or [],
            }
        )
    return out


def _int(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


_KIT_P_RE = re.compile(r"<p>((?:(?!</p>).)*?function kit replacement(?:(?!</p>).)*)</p>", re.S | re.I)
_NPM_RE = re.compile(r'href="https://www\.npmjs\.com/package/([^"]+)"')
_LINK_RE = re.compile(r'href="(https?://[^"]+)"')


def parse_kit(page: str) -> dict:
    """Read the publisher kit notice of a detail page.

    status: "publisher_kit" (with package), "none" (no publisher kit),
    or "unknown" (sentence not found / not understood).
    """
    m = _KIT_P_RE.search(page)
    if not m:
        return {"status": "unknown", "package": None, "text": ""}
    raw = m.group(1)
    text = re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()
    low = text.lower()
    if low.startswith("no publisher authored function kit"):
        links = [u for u in _LINK_RE.findall(raw)]
        return {"status": "none", "package": None, "text": text, "links": links}
    npm = _NPM_RE.search(raw)
    if "function kit replacement" in low and npm:
        pkg = htmllib.unescape(npm.group(1))
        return {"status": "publisher_kit", "package": pkg, "text": text}
    return {"status": "unknown", "package": None, "text": text}


def parse_detail(page: str, ref: str) -> dict:
    """Version facts of a detail page: runtimes, functions API, source commit."""
    state = parse_state(page)
    ver = state.get(f"extension-version/{ref}")
    if not isinstance(ver, dict):
        raise HubFormatError(f"extension-version/{ref} missing")
    spec = ver.get("spec") or {}
    runtimes: set[str] = set()
    fn_types: set[str] = set()
    for r in spec.get("resources") or []:
        t = r.get("type", "")
        if t.startswith("firebaseextensions.") and "function" in t.lower():
            fn_types.add("v2" if "v2function" in t.lower() else "v1")
            rt = (r.get("properties") or {}).get("runtime")
            if rt:
                runtimes.add(rt)
    return {
        "version": ver.get("id") or spec.get("version") or "",
        "released": (ver.get("createTime") or "")[:10],
        "source": ver.get("buildSourceUri") or "",
        "runtimes": sorted(runtimes),
        "functions_api": sorted(fn_types),
        "billing_required": bool(spec.get("billingRequired")),
        "license": spec.get("license") or "",
        "kit": parse_kit(page),
    }
