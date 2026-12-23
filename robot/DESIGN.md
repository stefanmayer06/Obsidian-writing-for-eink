# Design: Robot Framework test environment for Ink Notebook

Status: **approved and implemented.** This is the design as approved, updated to what was built. Section 8 lists
what changed while building it. For how to use it, see [README.md](README.md).

## 1. Goal

One command builds a self-contained **virtual test environment**. It holds real Obsidian, the Ink
Notebook plugin built from the working tree, and the Ink Notebook Bridge (the Android "testing app"), plus
stand-ins for every outside service. **Robot Framework** suites drive it like a user on a tablet: pen,
touch, toolbar, commands and files. Claude (or you) can run everything, one area, or a single test, and
can also keep the environment running and poke at it live.

## 2. What was verified before writing the design

| Question | Result |
|---|---|
| Can Obsidian run without root, Xvfb or GTK installed? | Yes. The missing libraries (GTK3, cairo, pango, cups, about 100 packages, 330 MB) are fetched with `apt-get download` and unpacked into a project folder. Obsidian 1.14.4 (Electron 43) runs with `--ozone-platform=headless`, so **no X server is needed**. |
| Screenshots and window size? | `Page.captureScreenshot` works. The window is sized through `@electron/remote`. |
| Real pen input? | CDP `Input.dispatchMouseEvent` with `pointerType: "pen"` arrives as `pointerdown`/`pointermove` with pen type, pressure and buttons. |
| Can desktop Obsidian act as Android so instant ink runs? | Yes. A small test-only plugin sets `Platform.isAndroidApp = true` before Ink Notebook loads (the object is writable). |
| Android emulator? | **No.** The development VM has no `/dev/kvm`, so an emulator would be unusably slow, and Boox's pen firmware doesn't exist in an emulator anyway. |

## 3. Architecture

```
 robot (Python venv) ──► Python keyword libraries ──CDP──► Obsidian (Electron, headless)
        │                         │                          ├─ vault (fresh per suite)
        │                         │                          ├─ ink-notebook (main.js from this tree)
        │                         │                          └─ test-hooks plugin (device shim, helpers)
        │                         │                                   │ WebSocket 127.0.0.1:47613
        │                         ├──WS──► Bridge host on the JVM ◄────┘   (real ControlSocket, Protocol,
        │                         │        (pen reader + firmware faked)    Calibration, StrokeCheck)
        │                         └─HTTP─► mock Azure Vision  ·  mock arXiv / Hugging Face Papers
        └─► results/<run>/report.html + log.html (screenshots, page errors, changed vault files on failure)
```

### 3.1 The virtual environment (`robot/.env/`, git-ignored)

`robot/bin/setup` builds it. It needs no root, can be run again safely, and uses tools already on
the system when they're there:

- **Python venv**: `robotframework`, `playwright` (Python; it connects to Obsidian over CDP and needs no
  browser download), `pillow`, `pypdf`.
- **Obsidian**: the AppImage, pinned to the `obsidian` devDependency version (1.14.4) and unpacked.
- **Missing system libraries** (Debian/Ubuntu: `apt-get download` + `dpkg -x`), loaded through
  `LD_LIBRARY_PATH` only for Obsidian.
- **JDK 17 + Android SDK**. These are only needed to compile the Bridge's code for its JVM host.
  `--no-bridge` skips them (the Boox suite is then skipped), and a JDK/SDK already on the system is used instead.
- **Node deps**: the root `npm ci` (to build the plugin), and `e2e/` (pdf-lib, the mock Azure).
- Roughly 2.5 GB on disk.

### 3.2 Profiles (who the user is)

| Profile | What it emulates |
|---|---|
| `desktop` | Obsidian desktop, 820×1180, mouse and pen |
| `tablet` | `app.emulateMobile(true)` (Obsidian's tablet layout), Boox Note Air size 702×936 CSS px at 2×, pen + touch |
| `boox` | `tablet` + e-ink mode + `Platform.isAndroidApp = true` + a Boox user agent + instant ink + the **Bridge host** + Android WebView event quirks (events at screen positions below a 24 px status bar, side-button bit dropped on pen-down) |

### 3.3 The Bridge ("testing app")

The real `BridgeService` needs Android and Boox firmware, so it can't run here. Its control code runs on the
JVM: `E2eServer.kt` (in the app's unit tests) hosts the real ControlSocket, Protocol, Calibration, the firmware
request and StrokeCheck. It broadcasts every request the firmware would receive (area, parts left out, pen,
paused/drawing and the reason, calibration) as `firmware-test` messages, and takes the **firmware's pen
reader**'s pen-downs as `raw-test` messages, so the suites check the full plugin ⇄ Bridge loop over the real
WebSocket, including strokes the firmware missed. What stays outside Robot is the Onyx SDK glue and the overlay
window. Those remain covered by `./gradlew testDebugUnitTest` and by testing on a real Boox.

### 3.4 Keyword libraries (Python, `robot/libraries/`)

- `TestEnv`: start/stop the environment (profile), restart Obsidian, reload the plugin, artifacts on failure.
- `Obsidian`: JavaScript, commands, files and views, vault checks, plugin settings, clicks and keys, dialogs,
  notices, window size, screenshots, page errors.
- `Ink`: tools, pen strokes (points, pressure, side button, Android's side button, eraser end, hold), words,
  boxes, lines, circles, fingers (tap, swipe, pinch), pages, undo/redo, zoom, the toolbar.
- `InkNotebook`: the plugin's features and the facts they leave (text pages, figures, papers, libraries,
  Mermaid, PDFs, settings, the transcription queue, performance measurements).
- `Bridge`: firmware requests (`Wait For Firmware Request    <JS predicate>`), the firmware's pen reader,
  strokes the firmware draws or misses, elements over the page.
- `Services`: Configure Azure (responses, 401/500 modes), Azure request counts, arXiv requests.

`robot/resources/common.resource` holds the readable keywords used across suites (*Open Ink Page*,
*Write Words*, *Erase Across*, *Select With Lasso*, *Flip To Text Page* …). Every failure automatically
attaches a screenshot, the page errors, the changed vault files and the page's state to the log.

### 3.5 Live session for Claude

`robot/bin/env up --profile boox` starts the environment and leaves it running. After that:
`env eval '<js>'`, `env shot`, `env pen x1,y1 x2,y2 …`, `env cmd <id>`, `env firmware`, `env errors`,
`env logs <name>`, `env status`, `env down`. Running `robot/bin/run --reuse …` attaches suites to the running
environment for fast iteration. A project skill (`.claude/skills/robot-tests/SKILL.md`) tells Claude how to set
up, run, read results and debug.

## 4. Layout

```
robot/
  README.md  DESIGN.md      how to set up, run, write tests, debug; this design
  requirements.txt          pinned Python deps
  bin/setup  bin/run  bin/env
  libraries/                TestEnv.py Obsidian.py Ink.py InkNotebook.py Bridge.py Services.py
    inkenv/                 the environment, session, input, Bridge client, CLI, listener
  resources/                common.resource
  fixtures/                 vault, test-hooks plugin, notes, an old Excalidraw page, libraries
  mocks/                    mock arXiv/HF (lifted out of e2e.mjs); the mock Azure stays in e2e/scripts
  suites/                   (below)
  .env/  results/           git-ignored
```

## 5. Coverage (suites as built)

Tags: `smoke`, `core` (every desktop and tablet suite), one per area, `boox`/`instant-ink`, `lifecycle`, `perf`,
and `known-issue` for a test that shows a known bug.

| Suite | Tests | Covers |
|---|---:|---|
| `00_smoke` | 5 | env up, the plugin from this build, no page errors, exactly the commands there should be, the mocks |
| `10_ink_pages` | 14 | new pages (folders, names, paper, links, text page), ink pages for existing notes, daily notes, matching up pairs, old single-file pages |
| `20_pen_tools` | 9 | handwriting, hold to snap, shapes, text box, saving, side-button eraser, undo, lasso and action bar, pen card |
| `30_gestures_erasers` | 14 | two-finger undo, three-finger redo, palm rejection, pinch zoom, eraser end, eraser modes, scribble erase, Android's side button, side button as lasso, snapping |
| `35_commands` | 16 | the ink page's commands, including the ones no other suite runs |
| `40_pages` | 7 | add pages, paper, overview, turning pages (arrows, swipe) |
| `50_files` | 7 | reload round trip, restart, Open as Markdown, embeds, Excalidraw migration |
| `60_transcription` | 13 | text page, paragraphs/lists/links, text boxes, live figures, typed notes |
| `61_recognition_errors` | 6 | Azure 500/401, the queue and its retry, recognition not set up |
| `70_pdf` | 7 | annotate PDF (rotated page), pen and highlighter, export annotated PDF / notebook PDF |
| `80_papers` | 10 | arXiv search/import, Hugging Face papers, opening again, adding pages |
| `90_diagrams` | 14 | flowcharts and connectors, fill, labels, My library, Excalidraw libraries, Mermaid in/out |
| `B0_settings_setup` | 7 | settings tab (shown, changed, saved, Test connection), setup assistant |
| `C0_tablet_eink` | 6 | tablet layout, Boox-sized toolbar fit, cards and menus, e-ink look |
| `D0_instant_ink` | 26 | (boox + bridge) arming, area/excludes, cards and dialogs, sidebars, pen changes, zoom, presses, missed strokes, hold to snap, the lease |
| `E0_lifecycle_perf` | 5 | disable/enable without errors, pen speed on a full page, page-turn time |

The 18 steps of the old `e2e/scripts/e2e.mjs` and the checks of `dev/fastink-e2e.cjs` are covered by these suites;
both scripts were removed. `e2e/scripts/screenshots.mjs`, the promo rig and the mock Azure stay.

## 6. Delivery

1. Environment, `setup`/`env`/`run`, the libraries, `00_smoke`, the Claude skill.
2. The old `e2e.mjs` ported into the desktop suites.
3. Tablet/Boox profiles, Bridge host, `D0_instant_ink` (ports `fastink-e2e`).
4. Gap suites (settings, commands, gestures, errors, lifecycle, perf).
5. Docs (`robot/README.md`, `docs/development.md`) and a CI workflow: smoke + core on pull requests, the full
   run (with the Bridge) nightly and on demand.

## 7. Known limits

- Android's real WebView and the Boox firmware are **emulated**, not run: event quirks are injected and
  the firmware is a report. Device-only bugs still need a Boox.
- Azure OCR, arXiv and Hugging Face are mocked.
- Screenshots come from a headless compositor. They're good for layout checks and the log, not pixel baselines.

## 8. What changed while building it

- **Ports**: DevTools 9250, mock Azure 18765, mock arXiv 18769 (the Bridge stays on the plugin's 47613), so a
  run doesn't collide with an Obsidian or mocks started by hand on 9222/8765/8769. The environment checks the
  ports before starting and says which one is taken.
- **The device config is inlined into the test-hooks plugin's `main.js`** when the vault is made: in Obsidian's
  tablet emulation plugins can't `require("fs")`, so a config file couldn't be read.
- **Settings open in the main window** (`settingsPopoutWindow: false` in the vault's `app.json`): Obsidian 1.14
  otherwise opens them in a second window.
- **`--in-process-gpu`**: without it the headless GPU process sometimes died ("GPU process isn't usable").
  A dead Obsidian, mock or Bridge now fails the run at once, with the end of its log.
- **Suites**: gestures and erasers share `30_gestures_erasers` (no `21_erasers_selection`); commands got their own
  `35_commands`; recognition errors `61_recognition_errors`; typed notes, side by side and matching up went to
  `10_ink_pages`/`60_transcription`/`35_commands` (no `A0_notes_layout`). An `InkNotebook` keyword library holds
  the feature keywords; one resource file was enough.
- **The Bridge's classes**: `./gradlew writeTestClasspath` now also builds the app's classes jar (it was missing
  on a fresh checkout), and `robot/bin/run` rebuilds the Bridge with the plugin.
- **No pabot or `network` tag**: a full run takes about 5 minutes, so parallel runs weren't needed, and nothing
  talks to the real arXiv.
- **A real bug found**: on the tablet layout, instant ink never tells the settings why it is off
  (`fastInkBridge.ts`, `notePage()` looks for `.mod-settings`, which also matches the drawer's settings button).
  The test is tagged `known-issue` until the bug is fixed.
