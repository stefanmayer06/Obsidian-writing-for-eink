# Screenshots and promo video

The end-to-end tests moved to [`../robot/`](../robot/README.md) (Robot Framework, in real Obsidian, also
playing a Boox with the Bridge). What stays here stages the README's screenshots and the promo video in
real Obsidian, with a fake Azure server (`scripts/mock-azure.mjs`, which the Robot tests use too) that
genuinely looks at the handwriting images: it finds ink, groups it into lines and words and labels the
lines with the texts it is given.

Linux only (uses Xvfb). Requirements: Node 20+, `xvfb`, the GTK/NSS libraries Electron needs.

```bash
npm run build                  # in the repo root
cd e2e
npm install                    # playwright-core, pngjs, pdf-lib
./scripts/download.sh          # Obsidian AppImage into e2e/bin
./scripts/fresh.sh             # fresh vault, start Obsidian + mock Azure
```

## Handwriting recognition on the device

`scripts/local.mjs` tests recognition on this device with the real model instead
of the fake Azure server: a damaged download is refused, the model is downloaded
in the settings, then the connection is cut. It checks that a page and a
six-page notebook are read completely, that the pen stays fast while handwriting
is read, that only changed lines are read again (also after a restart), and that
not a single request is made. `scripts/offline.sh` runs it in a network namespace
without a way out (Linux, unprivileged user namespaces):

```bash
./scripts/offline.sh bash -c './scripts/fresh.sh && node scripts/local.mjs'
```

Screenshots go to `e2e/shots/local`. The handwriting is the script font described
below, which is tidier than most people's; `INK_LINES=lines.json` adds a page of
real pen strokes.

## Screenshots for the README

`scripts/screenshots.mjs` stages the screenshots of the README (which is also
the plugin's page in Obsidian's community plugins) in the same setup:
handwriting traced from a single-stroke script font (`scripts/handwriting.mjs`,
Hershey "cursive", public domain), recognised by the mock Azure server, and
real arXiv results fetched with `curl` and served to Obsidian locally.

```bash
SCALE=2 W=1200 H=1400 ./scripts/fresh.sh   # twice the pixel density
node scripts/screenshots.mjs                # all scenes → e2e/shots/listing
node scripts/screenshots.mjs pdf            # or one scene (after "setup")
```

The images in `docs/` are these, scaled to 1440 × 1920 and reduced to 256
colours (libimagequant / pngquant).

The pen engine can also be tested without Obsidian, in a plain Chromium page:
`npm run harness` in the repo root (see `dev/`).

## Promo video

`promo/` records the footage of the 40-second promo video in the same setup
(the real plugin in Obsidian's tablet layout, written on with pen events) and
edits it into `docs/ink-notebook-promo.mp4` – see `promo/README.md`.
