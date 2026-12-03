"""Cloud Functions runtime calendar (deprecation and decommission dates).

Source: https://cloud.google.com/functions/docs/runtime-support
After the decommission date you can no longer create or update functions
on that runtime, and existing ones "may be disabled". An extension pinned
to such a runtime cannot be reinstalled or reconfigured as it is.

If the page cannot be read, FALLBACK (copied on 2026-12-03) is used.
"""
from __future__ import annotations

import html as htmllib
import re

URL = "https://cloud.google.com/functions/docs/runtime-support"

# runtime id -> (deprecation, decommission), as published on 2026-12-03
FALLBACK = {
    "nodejs26": ("2029-04-30", "2029-10-31"),
    "nodejs24": ("2028-04-30", "2028-10-31"),
    "nodejs22": ("2027-04-30", "2027-10-31"),
    "nodejs20": ("2026-04-30", "2026-10-30"),
    "nodejs18": ("2025-04-30", "2025-10-30"),
    "nodejs16": ("2024-01-30", "2025-01-30"),
    "nodejs14": ("2024-01-30", "2025-01-30"),
    "nodejs12": ("2024-01-30", "2025-01-30"),
    "nodejs10": ("2024-01-30", "2025-01-30"),
    "nodejs8": ("2020-06-05", "2021-02-01"),
    "nodejs6": ("2019-04-17", "2020-08-01"),
}

_ROW_SPLIT = re.compile(r"<tr[\s>]")  # the page leaves some </tr> out (Node.js 20 row, 2026-12)
_CELL_RE = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
_ID_RE = re.compile(r"^(nodejs|python|go|java|ruby|php|dotnet)\d+$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def _text(cell: str) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", cell))).strip()


def _date(s: str) -> str | None:
    """'2026-10-30' as is; 'Feb 2021' -> '2021-02-01'; blank -> None (not scheduled)."""
    s = s.strip()
    if _DATE_RE.match(s):
        return s
    m = re.match(r"^([A-Z][a-z]{2})\w* (\d{4})$", s)
    if m and m.group(1) in _MONTHS:
        return f"{m.group(2)}-{_MONTHS[m.group(1)]:02d}-01"
    return None


def parse(page: str) -> dict[str, tuple[str | None, str | None]]:
    """Every row with a runtime id and the last two cells as dates."""
    out: dict[str, tuple[str | None, str | None]] = {}
    for row in _ROW_SPLIT.split(page)[1:]:
        row = row.split("</table>")[0]
        cells = [_text(c) for c in _CELL_RE.findall(row)]
        rid = next((c for c in cells if _ID_RE.match(c)), None)
        if not rid or len(cells) < 4:
            continue
        out[rid] = (_date(cells[-2]), _date(cells[-1]))
    if not any(k.startswith("nodejs") for k in out):
        raise ValueError("no Node.js rows in the runtime table")
    return out


def state(runtime: str, calendar: dict, today: str) -> dict:
    """Status of one runtime on `today` (ISO date)."""
    dep, dec = calendar.get(runtime, (None, None))
    if runtime not in calendar:
        st = "unknown"
    elif dec and today >= dec:
        st = "decommissioned"
    elif dep and today >= dep:
        st = "deprecated"
    else:
        st = "supported"
    return {"runtime": runtime, "status": st, "deprecation": dep, "decommission": dec}


_ORDER = {"decommissioned": 0, "deprecated": 1, "unknown": 2, "supported": 3}


def worst(runtimes: list[str], calendar: dict, today: str) -> dict | None:
    """The runtime that blocks first. None if the extension has no functions."""
    if not runtimes:
        return None
    states = [state(r, calendar, today) for r in runtimes]
    return min(states, key=lambda s: (_ORDER[s["status"]], s["decommission"] or "9999"))
