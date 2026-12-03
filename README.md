# firebase-kit-index

Firebase Extensions shut down on **31 March 2027**. After that date you can no longer
install, update or reconfigure an extension. Google's answer is "function kits", but each
publisher has to ship its own, and Google does not list third-party ones.

This repo keeps one open table of the 112 extensions on the
[Extensions Hub](https://extensions.dev/extensions) and what replaces each of them:

| `exit` | Meaning |
|---|---|
| `publisher_kit` | The publisher ships a released function kit (the Hub says so, or `@firebase-function-kits/<id>` is past 0.0.x) |
| `kit_preview` | Google has a kit on npm under `@firebase-function-kits`, still at 0.0.1 with a release candidate on the `next` tag. Not announced on the Hub yet |
| `third_party_kit` | Someone else published a kit on npm. Not checked by Google or by this repo |
| `guide` | The publisher wrote a migration guide (in `data/guides.json`, with a source) |
| `none` | Nothing yet: fork the extension and keep it yourself |
| `unknown` | The Hub page could not be read |

Each row also has the active install count, the Node runtime(s) of the latest version,
functions v1/v2, the pinned source commit and the date of the last release.

## Runtimes

`runtime` is the oldest Node.js runtime in the extension's latest version, checked against
Google's [runtime support schedule](https://cloud.google.com/functions/docs/runtime-support).
After a runtime's decommission date you can no longer create or update functions on it, and
Google says existing ones "may be disabled". Node.js 20 was decommissioned on 2026-10-30, so an
extension pinned to Node.js 20 or older cannot be redeployed as it is. Node.js 22 is deprecated
on 2027-04-30 and decommissioned on 2027-10-31. If the schedule page cannot be read, the copy
from 2026-12-03 in `fki/runtimes.py` is used and `status.json` says so.

## Guides and tracking issues

`data/guides.json` is kept by hand: migration guides written by a publisher (`type: guide`,
counts as an exit) and public threads where the move is tracked (`type: issue`, shown only).
Each entry has a URL and the date it was checked. PRs that add one are welcome.

## Site and feed

<https://jesusborobia3.github.io/firebase-kit-index/> shows the table with filters by replacement and
runtime, a search box and a countdown to the shutdown. `feed.xml` is an RSS feed with one item when a kit
appears for an extension, when a kit leaves preview or changes version, and when an extension's
replacement changes. The log behind it is `data/events.json`.

## Check your project (GitHub Action)

`ext-exit-check` reads the `extensions` block of every `firebase.json` in your repo (and the
`extensions/*.env` files next to it) and leaves one annotation per instance on the line where it is
declared: a notice when the extension has a replacement, a warning when it has none yet, plus the
runtime of its latest version and whether your pinned version is behind the Hub.

```yaml
- uses: actions/checkout@v4
- uses: jesusborobia3/firebase-kit-index@main
  with:
    strict: "false"   # "true" fails the step when an extension has no replacement
```

Inputs: `path`, `strict`, `exclude` (comma-separated) and `data-url` (another `extensions.json`).
Outputs: `found` and `without-exit`. The data is the copy in this repo, refreshed every Monday.
Locally: `python3 -I fki/check.py path/to/project [--strict] [--json]`.

## Data

- `data/extensions.json`: one record per extension, sorted by active installs.
- `data/status.json`: when it was built, counts, and any errors.
- `data/events.json`: the change log behind the RSS feed (newest first).

## Run it

```sh
python3 -m fki.build          # reads the Hub (1.5 s pause per page) and npm
python3 -m fki.site .        # writes site/
python3 -m pytest -q
```

GitHub Actions runs the build every Monday (`weekly.yml`) and redeploys the site on every push and
once a day (`pages.yml`). No dependencies beyond Python 3.10+. Pages are cached in `.cache/` for 20 hours.
If the Hub or npm fails, the previous data is kept and the error goes to `status.json`.

## Sources

- Extensions Hub list and detail pages (the data is in the page's Angular transfer state;
  the kit notice is in the rendered HTML).
- npm registry search for packages that describe themselves as a Firebase function kit, plus
  a direct registry lookup of `@firebase-function-kits/<id>` for every Firebase and Google Cloud
  extension (npm search does not return most of them).
- [Cloud Run functions runtime support schedule](https://cloud.google.com/functions/docs/runtime-support).
- [Migration guide for extension users](https://firebase.google.com/docs/extensions/users/migrate).

Not affiliated with Google or Firebase.
