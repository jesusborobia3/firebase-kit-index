"""ext-exit-check: say what replaces each Firebase Extension a project uses.

Reads the `extensions` block of every firebase.json under a folder, plus the
`extensions/*.env` files next to it, and looks each instance up in
data/extensions.json (built by fki.build). One GitHub annotation per instance:

- ::notice   the extension has an exit (publisher kit, kit in preview,
             third-party kit or publisher guide), or it is local / not indexed
- ::warning  no replacement yet (fork it and maintain it yourself)
- ::error    same, but only with --strict

A Markdown summary goes to stdout and to $GITHUB_STEP_SUMMARY when it exists.
Exit code 1 only with --strict and at least one instance without an exit.

This file runs on its own (python3 -I path/to/check.py) so nothing in the
scanned repo can shadow an import. Standard library only.
"""
import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

SHUTDOWN = date(2027, 3, 31)
EXITS = {"publisher_kit", "kit_preview", "third_party_kit", "guide"}
SKIP_DIRS = {"node_modules", ".git", ".firebase", "functions/lib", "dist", "build", ".venv", "venv"}
EXIT_TEXT = {
    "publisher_kit": "publisher function kit",
    "kit_preview": "Google function kit in preview",
    "third_party_kit": "third-party function kit (not checked by Google)",
    "guide": "publisher migration guide",
    "none": "no replacement yet",
    "unknown": "Hub page could not be read",
}
REF_RE = re.compile(r"^([a-z0-9][a-z0-9-]*)/([a-z0-9][a-z0-9-]*)(?:@(.+))?$")


def parse_ref(value):
    """'pub/id@1.2.3' -> ('pub', 'id', '1.2.3'); local paths -> None."""
    if not isinstance(value, str):
        return None
    m = REF_RE.match(value.strip())
    if not m:
        return None
    return m.group(1), m.group(2), m.group(3)


def _line_of(text, needle, start=0):
    pos = text.find(needle, start)
    if pos < 0:
        return 1
    return text.count("\n", 0, pos) + 1


def find_firebase_json(root, exclude=()):
    root = Path(root)
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in SKIP_DIRS
            and (Path(rel_dir) / d).as_posix() not in SKIP_DIRS
            and not any(((Path(rel_dir) / d).as_posix() + "/").startswith(x.rstrip("/") + "/") for x in exclude)
        )
        if "firebase.json" in filenames:
            out.append(Path(dirpath) / "firebase.json")
    return out


def env_instances(ext_dir):
    """Instance names that have a params file in extensions/ (<instance>.env, .env.<project>, .secret.local)."""
    names = set()
    if ext_dir.is_dir():
        for f in ext_dir.iterdir():
            if f.is_file() and (f.name.endswith(".env") or ".env." in f.name or f.name.endswith(".secret.local")):
                names.add(f.name.split(".", 1)[0])
    return names


def scan(root, exclude=()):
    """List of instances: {file, line, instance, value, ref, env}."""
    root = Path(root)
    found = []
    for fj in find_firebase_json(root, exclude):
        rel = fj.relative_to(root).as_posix()
        text = fj.read_text("utf-8", errors="replace")
        try:
            conf = json.loads(text)
        except ValueError as e:
            found.append({"file": rel, "line": 1, "instance": None, "value": None, "ref": None,
                          "env": False, "parse_error": str(e)})
            continue
        exts = conf.get("extensions") if isinstance(conf, dict) else None
        envs = env_instances(fj.parent / "extensions")
        start = text.find('"extensions"')
        if isinstance(exts, dict):
            for inst, value in exts.items():
                found.append({"file": rel, "line": _line_of(text, f'"{inst}"', max(start, 0)),
                              "instance": inst, "value": value, "ref": parse_ref(value),
                              "env": inst in envs})
        listed = set(exts) if isinstance(exts, dict) else set()
        for inst in sorted(envs - listed):
            ext_rel = (fj.parent / "extensions").relative_to(root).as_posix()
            found.append({"file": ext_rel, "line": 0, "instance": inst, "value": None, "ref": None,
                          "env": True, "orphan_env": True, "firebase_json": rel})
    return found


def _ver(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3])


def _kit_line(entry):
    exit_ = entry.get("exit", "unknown")
    if exit_ == "guide":
        g = next((g for g in entry.get("guides") or [] if g.get("type") == "guide"), None)
        return f"{EXIT_TEXT['guide']}: {g['url']}" if g else EXIT_TEXT["guide"]
    if exit_ in EXITS:
        kits = entry.get("kits") or []
        kit = kits[0] if kits else None
        if kit:
            ver = kit.get("version") or kit.get("next") or ""
            return f"{EXIT_TEXT[exit_]}: {kit['name']} {ver}".rstrip() + f" ({kit.get('url', '')})"
        if (entry.get("hub_kit") or {}).get("package"):
            return f"{EXIT_TEXT[exit_]}: {entry['hub_kit']['package']}"
    return EXIT_TEXT.get(exit_, exit_)


def assess(found, index, today, strict=False):
    by_ref = {e["ref"]: e for e in index.get("extensions", [])}
    days = (SHUTDOWN - today).days
    when = (f"Extensions shut down on {SHUTDOWN.isoformat()} ({days} days)" if days > 0
            else f"Extensions shut down on {SHUTDOWN.isoformat()}")
    out = []
    for f in found:
        r = dict(f)
        if f.get("parse_error"):
            r.update(level="warning", exit=None, title="firebase.json could not be read",
                     message=f"Not valid JSON: {f['parse_error']}")
        elif f.get("orphan_env"):
            r.update(level="notice", exit=None, title=f"{f['instance']}: params file without an instance",
                     message=f"extensions/{f['instance']}.env is not listed in {f['firebase_json']}.")
        elif f["ref"] is None:
            r.update(level="notice", exit=None, title=f"{f['instance']}: local extension",
                     message=f"'{f['value']}' is a local path. Not in the index. "
                             f"{when}; local extensions need to become plain functions too.")
        else:
            pub, ext_id, pinned = f["ref"]
            e = by_ref.get(f"{pub}/{ext_id}")
            if e is None:
                r.update(level="notice", exit="unknown", title=f"{f['instance']}: {pub}/{ext_id} is not on the Hub",
                         message=f"{pub}/{ext_id} is not in the index of the public Extensions Hub. {when}.")
            else:
                exit_ = e.get("exit", "unknown")
                parts = [f"{e.get('name') or ext_id}: {_kit_line(e)}."]
                rt = e.get("runtime") or {}
                latest = e.get("version")
                if pinned and latest and _ver(pinned) < _ver(latest):
                    parts.append(f"Pinned {pinned}, latest on the Hub is {latest}.")
                if rt.get("runtime"):
                    node = rt["runtime"].replace("nodejs", "Node.js ")
                    if rt.get("status") == "decommissioned":
                        parts.append(f"The latest version runs on {node}, decommissioned on {rt.get('decommission')}: "
                                     "it cannot be redeployed as it is.")
                    elif rt.get("status") == "deprecated":
                        parts.append(f"The latest version runs on {node}, deprecated since {rt.get('deprecation')}.")
                if e.get("deprecated"):
                    parts.append("The publisher marked this extension as deprecated.")
                parts.append(f"{when}.")
                if exit_ in EXITS:
                    level = "notice"
                else:
                    level = "error" if strict else "warning"
                    if exit_ == "none":
                        parts.append("Option: fork it and keep it as your own functions "
                                     "(https://firebase.google.com/docs/extensions/users/migrate).")
                r.update(level=level, exit=exit_, entry=e,
                         title=f"{f['instance']}: {EXIT_TEXT.get(exit_, exit_)}",
                         message=" ".join(parts))
        out.append(r)
    return out


def _prop(s):
    return str(s).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A").replace(":", "%3A").replace(",", "%2C")


def _msg(s):
    return str(s).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def annotations(results):
    lines = []
    for r in results:
        loc = f"file={_prop(r['file'])}" + (f",line={r['line']}" if r.get("line") else "")
        lines.append(f"::{r['level']} {loc},title={_prop(r['title'])}::{_msg(r['message'])}")
    return lines


def summary(results, today):
    days = (SHUTDOWN - today).days
    rows = [r for r in results if r.get("instance") and not r.get("orphan_env")]
    head = (f"## Firebase Extensions exit check\n\n"
            f"Extensions shut down on {SHUTDOWN.isoformat()}"
            + (f" ({days} days left)" if days > 0 else "") + ".\n\n")
    if not rows:
        return head + "No extension instances found in firebase.json.\n"
    n_exit = sum(1 for r in rows if r.get("exit") in EXITS)
    head += f"{len(rows)} instance(s), {n_exit} with a replacement.\n\n"
    head += "| Instance | Extension | Replacement | Runtime |\n|---|---|---|---|\n"
    for r in rows:
        e = r.get("entry") or {}
        ext = r["value"] if isinstance(r.get("value"), str) else ""
        rt = (e.get("runtime") or {})
        rt_s = f"{rt.get('runtime', '')} ({rt.get('status', '')})" if rt.get("runtime") else ""
        repl = _kit_line(e) if e else (r.get("title", "").split(": ", 1)[-1])
        head += f"| `{r['instance']}` | `{ext}` | {repl.replace('|', '/')} | {rt_s} |\n"
    head += "\nData: https://github.com/jesusborobia3/firebase-kit-index\n"
    return head


def main(argv=None):
    here = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(prog="ext-exit-check")
    ap.add_argument("path", nargs="?", default=".")
    ap.add_argument("--data", default=str(here / "data" / "extensions.json"))
    ap.add_argument("--strict", action="store_true", help="fail when an instance has no replacement")
    ap.add_argument("--exclude", default="", help="comma-separated paths to skip")
    ap.add_argument("--today", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--json", action="store_true", help="print results as JSON instead")
    a = ap.parse_args(argv)
    today = date.fromisoformat(a.today) if a.today else date.today()
    index = json.loads(Path(a.data).read_text("utf-8"))
    exclude = [x.strip().strip("/") for x in a.exclude.split(",") if x.strip()]
    results = assess(scan(a.path, exclude), index, today, a.strict)
    base = os.path.relpath(a.path)
    if base != ".":
        for r in results:
            r["file"] = Path(os.path.normpath(os.path.join(base, r["file"]))).as_posix()
    if a.json:
        print(json.dumps([{k: v for k, v in r.items() if k != "entry"} for r in results], indent=1))
    else:
        for line in annotations(results):
            print(line)
        print(summary(results, today))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(summary(results, today))
    if os.environ.get("GITHUB_OUTPUT"):
        inst = [r for r in results if r.get("instance") and not r.get("orphan_env")]
        n_none = sum(1 for r in inst if r.get("level") in ("warning", "error") and r.get("exit"))
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            fh.write(f"found={len(inst)}\nwithout-exit={n_none}\n")
    return 1 if any(r["level"] == "error" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
