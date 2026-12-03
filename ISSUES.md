# Good first issues

Opened at launch with the label `good first issue`.

## 1. Add a replacement you know about (with a source)

If you moved off an extension and know a kit, a package or a publisher guide that replaces it,
add it to `data/guides.json` (`type: guide` for a publisher guide, `type: issue` for a public
tracking thread) with the URL and the date you checked it. Third-party npm kits are picked up
automatically when the package name contains the extension id; if yours isn't, say so here.

## 2. Runtime missing for 8 extensions

`firestore-send-email`, `firestore-typesense-search`, `firestore-shorten-urls-bitly`,
`mailersend-email`, `back-up-firestore-to-storage`, `trigger-github-issues-from-crashlytics`,
`firebase-alerts` and `firestore-to-mongodb` come out with no runtime: their Hub page has no
`runtime` in the `spec`. Read it from `extension.yaml` at the pinned commit (`source` field) as a
fallback in `fki/hub.py`, with a test.

## 3. Match the two orphan kits on npm

`unmatched_kits` in `data/extensions.json` lists `@war10ck222/pocket-url` (a Dynamic Links
replacement, not an extension) and `@aldel/test-func-kit`. Decide whether either replaces an
extension and, if not, add an ignore list so they don't show up every week.

## 4. Stripe Payments: link the move threads

Stripe Payments (`stripe/firestore-stripe-payments`, 16,400 installs, Node 14) and the
Invertase version (6,700, Node 20) have no entry in `data/guides.json`. Find the public issues or
discussions where the move is tracked and add them as `type: issue`.

## 5. Action: read `.firebaserc` targets

`ext-exit-check` reads `firebase.json` and `extensions/*.env`. Projects with several Firebase
projects keep per-project params in `extensions/<instance>.<project>.env`. Show which projects use
each instance in the annotation.
