# Robot tests: Ink Notebook in a live, virtual environment

These are the end-to-end tests of Ink Notebook, written for [Robot Framework](https://robotframework.org).
`robot/bin/setup` builds a self-contained environment: real **Obsidian**, the **plugin built from this
working tree**, the **Bridge app's** real control code (on the JVM, with the Boox firmware replaced by a
report), and stand-ins for Azure, arXiv and Hugging Face. The suites drive it as a user on a tablet would,
with real pen events (pressure, side button, eraser end), fingers, the toolbar, commands and files. They
check the results in the plugin, the vault and the Bridge.

No root, no X server, no Android emulator: Obsidian runs headless (`--ozone-platform=headless`), and the
libraries it lacks are unpacked into `robot/.env`.

```
 robot (Python venv) ─► keyword libraries ──CDP──► Obsidian 1.14 (Electron, headless)
        │                    │                       ├─ a fresh vault per suite
        │                    │                       ├─ ink-notebook (main.js from this tree)
        │                    │                       └─ test-hooks (plays a device; collects errors)
        │                    │                                 │ WebSocket 127.0.0.1:47613
        │                    ├──WS──► the Bridge's host ◄──────┘  (real ControlSocket, Protocol, Calibration,
        │                    │        on the JVM (E2eServer.kt)    firmware request, StrokeCheck)
        │                    │        └ firmware: a report; its pen reader: played by the tests
        │                    └─HTTP─► mock Azure Vision (looks at the images) · mock arXiv / Hugging Face
        └─► robot/results/<run>/log.html, report.html (screenshots; page errors and vault changes on failure)
```

## Set up (once)

Linux x86-64 with `apt-get` (Debian/Ubuntu), Python 3.10+, Node 20+.

```bash
robot/bin/setup              # everything (about 2.5 GB in robot/.env, git-ignored)
robot/bin/setup --no-bridge  # without Java/Android: the Boox suites are then skipped
```

It is safe to run again (`--force` starts over). It sets up:

- a Python venv (`requirements.txt`)
- the Node packages (root and `e2e/`)
- Obsidian (the AppImage of the version in `package.json`'s `obsidian` devDependency)
- the system libraries Obsidian lacks, unpacked with `apt-get download` and used only by Obsidian
- a JDK 17 and the Android SDK, if there are none already
- the Bridge's classes for its JVM host (`./gradlew writeTestClasspath`)

## Run

```bash
robot/bin/run                                  # every suite (about 11 minutes)
robot/bin/run -i smoke -i core                 # by tag (what CI runs on pull requests)
robot/bin/run robot/suites/60_transcription.robot
robot/bin/run -t "Scribbling*"                 # one test, by name
robot/bin/run --profile tablet robot/suites/20_pen_tools.robot   # a desktop suite on another device
robot/bin/run --offline -i on-device           # recognition on the device, in a sandbox without a network
```

Each run first builds the plugin (and the Bridge, about a second if nothing changed); `--no-build` skips that.
Every suite gets a fresh environment and vault. Results go to `robot/results/<time>/` (`latest` points to
the newest run). `log.html` has every keyword, the screenshots, and for a failed test: a screenshot, the
page errors, the vault files it changed and the page's state. Tests tagged `known-issue` (a known bug) are
skipped while they fail, and show up once the bug is fixed.

`--offline` runs the suites in a network of their own that has localhost and nothing else (it needs unprivileged
user namespaces, and works for suites that download nothing else). `D1_boox_on_device` reads a page of somebody's
real handwriting if it gets one: `--variable INK_LINES:lines.json`, with
`[{"text": "…", "strokes": [[[x, y], …], …]}, …]`. The repository has none: such data sets have their own licences.

## A live environment to explore

```bash
robot/bin/env up --profile boox     # start one and leave it running (desktop | tablet | boox)
robot/bin/env cmd ink-notebook:new-page
robot/bin/env pen 100,150 200,180 300,150      # a pen stroke (page coordinates; --side, --client)
robot/bin/env eval '__t.pageInfo()'            # any JavaScript in Obsidian, printed as JSON
robot/bin/env shot                              # a screenshot
robot/bin/env firmware                          # (boox) the Bridge's last request to the firmware
robot/bin/env errors | logs bridge | status | open <path>
robot/bin/run --reuse robot/suites/40_pages.robot   # run suites against it (fast; it keeps running)
robot/bin/env down
```

In Obsidian's window, `window.__t` has helpers: `plugin()`, `view()`, `surface()`, `pageInfo()`,
`read(path)`, `waitFor(fn)`. `window.__obsidian` is Obsidian's API module.

## Devices (profiles)

| Profile | What it plays |
|---|---|
| `desktop` | Obsidian desktop, 820 × 1180, pen and mouse |
| `tablet` | Obsidian's tablet layout (`app.emulateMobile`), a Boox Note Air's 702 × 936 CSS px at 2×, pen and fingers |
| `boox` | `tablet` + e-ink + Android (`Platform.isAndroidApp`, a Boox user agent, events at screen positions below a 24 px status bar) + instant ink, with the Bridge's host running |

## The suites

| Suite | Tests | What they cover |
|---|---:|---|
| `00_smoke` | 5 | the plugin from this build loads cleanly; exactly the commands there should be; the mocks answer |
| `10_ink_pages` | 14 | new pages (name, folder, text page, links, paper, toolbar); ink pages for notes that exist, daily notes, old pages that were their own note, matching up pairs, choosing the folder |
| `20_pen_tools` | 9 | handwriting, hold to snap, shape tool, text box, saving; side-button eraser, undo, lasso and action bar, pen card |
| `30_gestures_erasers` | 14 | two-finger undo, three-finger redo, palm rejection, pinch zoom; eraser end, the eraser's modes, scribbling out, the side button as Android reports it and as the lasso, snapping shapes |
| `35_commands` | 16 | every command of the ink page, and the ones other suites do not run |
| `40_pages` | 7 | adding pages, paper, the page overview, turning pages (arrows, swipe) |
| `50_files` | 7 | reload of the plugin and restart of Obsidian, Open as Markdown, embeds, converting Excalidraw pages |
| `60_transcription` | 13 | flipping to the text page: paragraphs, lists, links, text boxes, live figures; typed notes on the ink page |
| `61_recognition_errors` | 6 | Azure failing or refusing the key, the queue and its retry, recognition not set up |
| `62_on_device` | 15 | handwriting read by the device's own model (the real one): settings, the download, only changed lines read again, restart, drawings, lasso, no requests; back to Azure |
| `70_pdf` | 7 | annotating a PDF (rotated pages), pen and highlighter on it, exporting the annotated PDF and the notebook |
| `80_papers` | 10 | arXiv and Hugging Face: popular papers, search, import, opening again, adding a paper's pages |
| `90_diagrams` | 14 | flowchart shapes, attached arrows, fill, labels, My library, Excalidraw libraries, Mermaid diagrams |
| `B0_settings_setup` | 7 | the settings tab (shown, changed, saved, Test connection), the setup assistant on the first run |
| `C0_tablet_eink` | 6 | the tablet layout with the e-ink look: the toolbar fits, cards and menus, writing and flipping |
| `D0_instant_ink` | 26 | (boox) the plugin ⇄ Bridge loop: placement, area, parts left out, pens, zoom, presses, dialogs and sidebars, missed strokes, hold to snap, the lease |
| `D1_boox_on_device` | 10 | (boox) a whole notebook read on the device while the pen writes with instant ink, also with busy processors; real handwriting if given |
| `E0_lifecycle_perf` | 5 | the pen's speed on a full page, turning to it; turning the plugin off and on again |

Tags: `smoke`, `core` (the fast set CI runs on pull requests), and one per area (`pen`, `pdf`, `boox`, `perf` …).

## Writing tests

A suite starts from `../resources/common.resource` and opens its environment in its suite setup:

```robot
*** Settings ***
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open Test Environment          # or: Open Test Environment    boox
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           core    pen

*** Test Cases ***
Scribbling Over A Word Erases It
    Open Ink Page
    Write Word    100    150    200    30
    Write Word    100    300    200    30
    ${scribble}=    Get Path Points    100,160    300,163    100,166    300,169    100,172    300,175    step=4
    Draw Stroke    ${scribble}
    Page Should Have    strokes=1        # the word scribbled over is gone, with the scribble
```

The keyword libraries in `libraries/`:

- `TestEnv`: start, stop and restart the environment; reload the plugin; artifacts on failure.
- `Obsidian`: JavaScript, commands, files and views, the vault, settings, clicks and keys, dialogs,
  notices, screenshots, page errors.
- `Ink`: tools, pen strokes (points in page coordinates; side button, Android's side button, the eraser end,
  hold), shapes to draw, fingers (tap, swipe, pinch), pages, undo, zoom, the toolbar.
- `InkNotebook`: the plugin's features and the facts they leave behind: text pages, figures, papers,
  libraries, Mermaid, PDFs, settings, the queue.
- `Bridge`: what the firmware is asked (`Wait For Firmware Request    m.armed && m.exclude.length === 0`),
  the firmware's pen reader, strokes the firmware draws or misses.
- `OnDevice`: recognition on the device with its real model: readable handwriting (a script font), what was
  read and how correctly, the pen's delay, long blocks, busy processors, requests made, the network cut.
- `Services`: the mock Azure (texts to return, `mode=500` or `mode=401`) and the mock arXiv's requests.

The keyword documentation is available as HTML, for example:
`robot/.env/venv/bin/python -m robot.libdoc -P robot/libraries robot/libraries/Ink.py ink.html`.

Notes:

- The tests in a suite run in order and share the environment (and its open page); keep each one meaningful
  on its own, and put what they all need in the suite setup.
- `Finish Test` closes dialogs. Checks that need a dialog to stay open belong in the same test.
- Fingers right after the pen count as a palm (700 ms): wait before a gesture.
- A known bug gets a test tagged `known-issue`, with the bug in its documentation.

## How it works

- `inkenv/environment.py` makes the vault (the plugin's files, test settings, the `test-hooks` plugin), and starts
  the mock Azure (`e2e/scripts/mock-azure.mjs`), the mock arXiv / Hugging Face (`mocks/mock-papers.mjs`), the
  Bridge's host and Obsidian. Ports: DevTools 9250, Azure 18765, arXiv 18769, the model's download 18770, the Bridge 47613 (the plugin's).
  If one is taken, it says so.
- `fixtures/plugins/test-hooks` loads before Ink Notebook and plays the device (Platform flags, user agent,
  screen positions of events). It also exposes `__obsidian` and `__t`, and collects page errors.
- Pen input goes through Chrome's input pipeline (CDP `Input.dispatchMouseEvent` with `pointerType: "pen"`),
  fingers through `Input.dispatchTouchEvent`. The eraser end (buttons 32), which CDP cannot send, is a
  `PointerEvent` in the page.
- The Bridge's host is `android/app/src/test/kotlin/…/E2eServer.kt`. It broadcasts every firmware request as
  `{"type": "firmware-test", …}` and takes the pen reader's pen-downs as `{"type": "raw-test", x, y, t}`; the
  tests connect to it from inside Obsidian's window.

## Limits

- Android's WebView and the Boox firmware are played, not run: the event quirks are reproduced and the firmware is
  a report. What only a Boox shows (the firmware drawing) still needs a Boox.
- Azure, arXiv and Hugging Face are stand-ins.
- The processor is this computer's: how long a Boox takes to read a line, only a Boox can say. `D1_boox_on_device`
  also runs with other programs on every core, which is only a rough stand-in for a slower device.
- Screenshots come from a headless compositor: good for the log and for layout, not for pixel baselines.
