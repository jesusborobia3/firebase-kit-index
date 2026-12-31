"""Build the static site in site/ from data/.

site/index.html   countdown, summary, filterable table of the 112 extensions
site/feed.xml     RSS from data/events.json (new kits, kits leaving preview, exit changes)
site/data/        extensions.json, status.json, events.json, guides.json as published

    python -m fki.site [root]
"""
from __future__ import annotations

import json
import shutil
import sys
from datetime import date, datetime, timezone
from email.utils import format_datetime
from html import escape
from pathlib import Path

BASE = "https://jesusborobia3.github.io/firebase-kit-index/"
REPO = "https://github.com/jesusborobia3/firebase-kit-index"
SHUTDOWN = "2027-03-31"

EXITS = [  # value, label, explanation
    ("publisher_kit", "Publisher kit", "The publisher ships a released function kit."),
    ("kit_preview", "Kit in preview", "Google has a kit on npm at 0.0.1 with a release candidate. Not announced yet."),
    ("third_party_kit", "Third-party kit", "Someone else published a kit on npm. Not checked by Google or by this site."),
    ("guide", "Guide", "The publisher wrote a migration guide."),
    ("none", "Nothing yet", "Fork the extension and maintain it yourself."),
    ("unknown", "Unknown", "The Hub page could not be read."),
]
RUNTIMES = [
    ("decommissioned", "Runtime retired", "Its Node version can no longer be deployed."),
    ("deprecated", "Runtime deprecated", "Still deploys, retirement date set."),
    ("supported", "Runtime supported", ""),
    ("no_functions", "No functions", "No Cloud Functions, or runtime not listed on the Hub."),
]


def runtime_status(rec: dict) -> str:
    return (rec.get("runtime") or {}).get("status") or "no_functions"


def _fmt(n) -> str:
    return f"{n:,}" if isinstance(n, int) else "?"


def _exit_cell(rec: dict) -> str:
    label = dict((v, l) for v, l, _ in EXITS).get(rec["exit"], rec["exit"])
    parts = [f'<span class="x x-{escape(rec["exit"])}">{escape(label)}</span>']
    for k in rec.get("kits") or []:
        ver = escape(k.get("version") or "")
        nxt = f' <span class="muted">next {escape(k["next"])}</span>' if k.get("next") and k.get("stage") == "preview" else ""
        parts.append(f'<br><a href="{escape(k["url"])}"><code>{escape(k["name"])}</code></a> {ver}{nxt}')
    for g in rec.get("guides") or []:
        kind = "guide" if g.get("type") == "guide" else "thread"
        parts.append(f'<br><a href="{escape(g["url"])}">{kind}: {escape(g.get("title", ""))}</a>')
    return "".join(parts)


def _runtime_cell(rec: dict) -> str:
    rt = rec.get("runtime")
    if not rt:
        return '<span class="muted">—</span>'
    node = escape(rt["runtime"].replace("nodejs", "Node "))
    st = rt["status"]
    if st == "decommissioned":
        return f'<span class="bad">{node}</span><br><span class="muted">retired {escape(rt["decommission"])}</span>'
    if st == "deprecated":
        return f'<span class="warn">{node}</span><br><span class="muted">retires {escape(rt["decommission"])}</span>'
    return f'{node}<br><span class="muted">until {escape(rt.get("decommission") or "?")}</span>'


def _row(rec: dict) -> str:
    search = " ".join([rec.get("name") or "", rec["ref"], rec.get("publisher") or "",
                       " ".join(k["name"] for k in rec.get("kits") or [])]).lower()
    api = "/".join(rec.get("functions_api") or [])
    return (f'<tr data-exit="{escape(rec["exit"])}" data-rt="{runtime_status(rec)}" data-q="{escape(search)}">'
            f'<td><a href="{escape(rec["hub_url"])}">{escape(rec.get("name") or rec["ref"])}</a>'
            f'<br><span class="muted">{escape(rec.get("publisher") or "")} · <code>{escape(rec["ref"])}</code></span></td>'
            f'<td class="num">{_fmt(rec.get("active_installs"))}</td>'
            f'<td>{_exit_cell(rec)}</td>'
            f'<td>{_runtime_cell(rec)}{"<br><span class=muted>functions " + escape(api) + "</span>" if api else ""}</td>'
            f'<td>{escape(rec.get("version") or "")}<br><span class="muted">{escape(rec.get("released") or "")}</span></td></tr>')


CSS = """
body{font:16px/1.5 system-ui,sans-serif;max-width:72rem;margin:2rem auto;padding:0 1rem;color:#222}
h1{margin-bottom:.2rem}table{border-collapse:collapse;width:100%;margin:1rem 0}
th,td{text-align:left;padding:.35rem .5rem;border-bottom:1px solid #ddd;vertical-align:top}
th{background:#f4f4f4;position:sticky;top:0}.num{text-align:right;white-space:nowrap}
.muted{color:#777;font-size:.8rem}.bad{color:#b00020;font-weight:600}.warn{color:#a15c00;font-weight:600}
.x{font-size:.8rem;padding:0 .35rem;border-radius:3px;white-space:nowrap}
.x-publisher_kit{background:#d4edda}.x-kit_preview{background:#e2ecff}.x-third_party_kit{background:#fff3cd}
.x-guide{background:#e8e0f5}.x-none{background:#f8d7da}.x-unknown{background:#eee}
.big{font-size:2rem;font-weight:700}.cards{display:flex;flex-wrap:wrap;gap:1rem;margin:1rem 0}
.cards div{border:1px solid #ddd;border-radius:6px;padding:.5rem .8rem;min-width:11rem}
fieldset{border:1px solid #ddd;margin:.5rem 0}label{margin-right:1rem;white-space:nowrap}
.hide{display:none}input[type=search]{font:inherit;padding:.2rem .4rem;width:18rem;max-width:100%}
code{font-size:.85em}
"""

JS = """
const ex=[...document.querySelectorAll('input[name=exit]')],rt=[...document.querySelectorAll('input[name=rt]')];
const q=document.getElementById('q'),count=document.getElementById('count');
function apply(){
  const e=new Set(ex.filter(b=>b.checked).map(b=>b.value)),r=new Set(rt.filter(b=>b.checked).map(b=>b.value));
  const t=q.value.trim().toLowerCase();let n=0;
  document.querySelectorAll('#ext tbody tr').forEach(tr=>{
    const show=e.has(tr.dataset.exit)&&r.has(tr.dataset.rt)&&(!t||tr.dataset.q.includes(t));
    tr.classList.toggle('hide',!show);if(show)n++;});
  count.textContent=n;
}
[...ex,...rt].forEach(b=>b.addEventListener('change',apply));q.addEventListener('input',apply);
const d=Math.ceil((Date.parse('SHUTDOWN')-Date.now())/864e5);
document.getElementById('days').textContent=d>0?d:0;
apply();
"""


def render_index(data: dict, status: dict, today: date) -> str:
    recs = data["extensions"]
    s = data.get("summary") or {}
    days = (date.fromisoformat(SHUTDOWN) - today).days
    total = s.get("active_installs") or 0
    routed = s.get("active_installs_with_route") or 0
    pct = round(100 * routed / total) if total else 0
    by_exit = s.get("by_exit") or {}
    no_route = by_exit.get("none", 0) + by_exit.get("unknown", 0)
    retired = (s.get("by_runtime") or {}).get("decommissioned", 0)
    exit_boxes = "".join(
        f'<label title="{escape(h)}"><input type="checkbox" name="exit" value="{v}" checked> '
        f'<span class="x x-{v}">{escape(l)}</span> ({by_exit.get(v, 0)})</label>'
        for v, l, h in EXITS if by_exit.get(v) or v != "unknown")
    by_rt = s.get("by_runtime") or {}
    rt_boxes = "".join(
        f'<label title="{escape(h)}"><input type="checkbox" name="rt" value="{v}" checked> {escape(l)} ({by_rt.get(v, 0)})</label>'
        for v, l, h in RUNTIMES if by_rt.get(v) or v != "deprecated")
    legend = "".join(f'<li><span class="x x-{v}">{escape(l)}</span> {escape(h)}</li>' for v, l, h in EXITS)
    errs = status.get("errors") or []
    health = (f'<p class="warn">The last run had {len(errs)} read error(s); those rows keep the previous data '
              f'(see <a href="data/status.json">status.json</a>).</p>' if errs else
              f'<p class="muted">All sources read correctly on {escape((status.get("generated") or "")[:10])}.</p>')
    rows = "\n".join(_row(r) for r in recs)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Firebase Extensions shutdown: what replaces each extension</title>
<meta name="description" content="Firebase Extensions shut down on 31 March 2027. For each of the {len(recs)} extensions on the Hub: function kit, third-party kit, guide or nothing, plus its Node runtime. Updated weekly.">
<link rel="alternate" type="application/rss+xml" title="Firebase function kits" href="feed.xml">
<style>{CSS}</style></head><body>
<h1>What replaces each Firebase Extension</h1>
<p>Firebase Extensions shut down on <strong>31 March 2027</strong>. After that you can't install, update or reconfigure one.
Google's replacement is the "function kit", but each publisher has to ship its own. This table checks all {len(recs)} extensions
on the <a href="https://extensions.dev/extensions">Extensions Hub</a> and npm every week.</p>
<div class="cards">
<div><span class="big" id="days">{days}</span><br>days to the shutdown</div>
<div><span class="big">{no_route}</span><br>of {len(recs)} extensions with no replacement yet</div>
<div><span class="big">{pct}%</span><br>of {_fmt(total)} active installs have a kit (most in preview)</div>
<div><span class="big">{retired}</span><br>extensions on a retired Node runtime</div>
</div>
<p><a href="feed.xml">RSS: new kits and kits leaving preview</a> · <a href="data/extensions.json">extensions.json</a> · <a href="{REPO}">GitHub</a></p>
{health}
<fieldset><legend>Replacement</legend>{exit_boxes}</fieldset>
<fieldset><legend>Runtime of the latest version</legend>{rt_boxes}</fieldset>
<p><input type="search" id="q" placeholder="Search name, publisher or package"> <span class="muted"><span id="count">{len(recs)}</span> shown</span></p>
<table id="ext"><thead><tr><th>Extension</th><th class="num">Active installs</th><th>Replacement</th><th>Runtime</th><th>Latest</th></tr></thead>
<tbody>
{rows}
</tbody></table>
<h2>What the labels mean</h2>
<ul>{legend}</ul>
<p>Runtime is the oldest Node.js version among the functions of the extension's latest version, checked against Google's
<a href="https://cloud.google.com/functions/docs/runtime-support">runtime support schedule</a>. A retired runtime means you can't
create or update functions on it, so the extension can't be redeployed as it is. Node.js 22 is deprecated on 2027-04-30.</p>
<h2>Method</h2>
<ul>
<li>A GitHub Actions job reads the Hub list and every extension page each Monday. The kit notice comes from the page text; installs, versions and runtimes from the data embedded in the page.</li>
<li>npm: three searches for packages that call themselves Firebase function kits, plus a direct lookup of <code>@firebase-function-kits/&lt;id&gt;</code> for every Firebase and Google Cloud extension. Search does not return most of those.</li>
<li>Guides and tracking threads are added by hand in <a href="{REPO}/blob/main/data/guides.json">guides.json</a>, each with its source and the date it was checked.</li>
<li>If a page fails, that row keeps last week's data and the note above says so.</li>
<li>Third-party kits are listed, not reviewed. Read the code before you deploy one.</li>
</ul>
<p class="muted">Not affiliated with Google or Firebase. Code MIT, data CC0. Know a replacement that is missing?
<a href="{REPO}/issues">Open an issue</a> or a PR to <code>data/guides.json</code>. Built {escape(today.isoformat())}.</p>
<script>{JS.replace("SHUTDOWN", SHUTDOWN)}</script>
<script data-goatcounter="https://jesusbs14.goatcounter.com/count" async src="https://gc.zgo.at/count.js"></script>
</body></html>
"""


def render_rss(log: list[dict], limit: int = 100) -> str:
    out = []
    for e in log[:limit]:
        try:
            when = datetime.fromisoformat(e["date"]).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        guid = f'{e["ref"]}/{e["kind"]}/{e["date"]}/{e["text"]}'
        out.append(f"<item><title>{escape(e['text'])}</title><link>{escape(e.get('url') or BASE)}</link>"
                   f"<guid isPermaLink=\"false\">{escape(guid)}</guid>"
                   f"<pubDate>{format_datetime(when)}</pubDate>"
                   f"<description>{escape(e['text'])} Extension: {escape(e['ref'])}.</description></item>")
    return ('<?xml version="1.0" encoding="utf-8"?>\n<rss version="2.0"><channel>'
            f"<title>Firebase Extensions: new function kits</title><link>{BASE}</link>"
            "<description>A new item when a kit appears for a Firebase Extension, leaves preview, or an extension's replacement changes.</description>"
            + "".join(out) + "</channel></rss>\n")


def build(root: str | Path = ".", today: date | None = None) -> Path:
    root = Path(root)
    today = today or datetime.now(timezone.utc).date()
    data = json.loads((root / "data" / "extensions.json").read_text())
    sp = root / "data" / "status.json"
    status = json.loads(sp.read_text()) if sp.exists() else {}
    ep = root / "data" / "events.json"
    log = json.loads(ep.read_text()) if ep.exists() else []
    site = root / "site"
    if site.exists():
        shutil.rmtree(site)
    (site / "data").mkdir(parents=True)
    (site / "index.html").write_text(render_index(data, status, today))
    (site / "feed.xml").write_text(render_rss(log))
    for f in ("extensions.json", "status.json", "events.json", "guides.json"):
        if (root / "data" / f).exists():
            shutil.copy(root / "data" / f, site / "data" / f)
    (site / ".nojekyll").write_text("")
    return site


if __name__ == "__main__":
    print(build(*sys.argv[1:]))
