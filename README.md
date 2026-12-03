# firebase-kit-index

Firebase Extensions shut down on **31 March 2027**. After that date you can no longer
install, update or reconfigure an extension. Google's answer is "function kits", but each
publisher has to ship its own, and Google does not list third-party ones.

This repo keeps one open table of the 112 extensions on the
[Extensions Hub](https://extensions.dev/extensions) and what replaces each of them:

| `exit` | Meaning |
|---|---|
| `publisher_kit` | The publisher ships a function kit (the Hub says so, or it is in `@firebase-function-kits`) |
| `third_party_kit` | Someone else published a kit on npm. Not checked by Google or by this repo |
| `guide` | The publisher wrote a migration guide (added by hand, with a source) |
| `none` | Nothing yet: fork the extension and keep it yourself |
| `unknown` | The Hub page could not be read |

Each row also has the active install count, the Node runtime(s) of the latest version,
functions v1/v2, the pinned source commit and the date of the last release.

## Data

- `data/extensions.json`: one record per extension, sorted by active installs.
- `data/status.json`: when it was built, counts, and any errors.

## Run it

```sh
python3 -m fki.build          # reads the Hub (1.5 s pause per page) and npm
python3 -m pytest -q
```

No dependencies beyond Python 3.10+. Pages are cached in `.cache/` for 20 hours.
If the Hub or npm fails, the previous data is kept and the error goes to `status.json`.

## Sources

- Extensions Hub list and detail pages (the data is in the page's Angular transfer state;
  the kit notice is in the rendered HTML).
- npm registry search: the `@firebase-function-kits` scope and packages that describe
  themselves as a Firebase function kit.
- [Migration guide for extension users](https://firebase.google.com/docs/extensions/users/migrate).

Not affiliated with Google or Firebase.
