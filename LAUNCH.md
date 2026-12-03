# Launch checklist

Target: public repo `firebase-kit-index` on the project's GitHub account, site on GitHub Pages
(`https://<account>.github.io/firebase-kit-index/`).

## Before the first push

- [x] `python3 -m pytest -q` green (40 tests).
- [x] `data/extensions.json`, `status.json`, `events.json` and `guides.json` committed (pass of 2026-12-03).
- [x] `site/` is built by `pages.yml`, not committed.

## Publish

1. Create the public repo with the API (`POST /user/repos`), push `main`.
2. Pages: source **GitHub Actions** (`POST /repos/{owner}/{repo}/pages` with `build_type: workflow`).
3. The push to `main` runs `pages.yml`. `weekly.yml` runs on Mondays at 05:37 UTC.
4. `curl -sI https://<account>.github.io/firebase-kit-index/` returns 200 and `feed.xml` opens.
5. Open the issues in `ISSUES.md` with the label `good first issue`.

Launched 2026-12-03 (repo created with the API, Pages enabled after the first push, so the first deploy was redone with the next commit).

## Repo settings

- Description: "What replaces each Firebase Extension before the 31 March 2027 shutdown: function kits, third-party kits, guides, and the Node runtime of each."
- Topics: `firebase`, `firebase-extensions`, `cloud-functions`, `migration`, `github-action`, `open-data`.
- Website: the Pages URL.

## Facts for posts (pass of 2026-12-03)

- 112 extensions on the Hub, 289,040 active installs between them.
- 15 have somewhere to go: 2 released publisher kits (BigQuery export, RevenueCat), 1 third-party
  kit on npm (Algolia, not from Algolia) and 12 Google kits still in preview under
  `@firebase-function-kits` (0.0.1, release candidate on `next`): Send Email, Resize Images,
  Delete User Data, Translate, Counter, GenAI Chatbot and others. npm search does not return them.
- Those 15 cover 84 % of active installs. The other 97 extensions have nothing yet.
- 79 extensions ship a Node.js runtime that Google has already decommissioned (20 or older):
  37,080 active installs. Stripe Payments (16,400) is on Node 14; the Invertase Stripe one (6,700) on Node 20.
- Node.js 22, the runtime of the kits, is deprecated on 2027-04-30, one month after the shutdown.
