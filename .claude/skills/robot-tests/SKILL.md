---
name: robot-tests
description: Run, write and debug Ink Notebook's end-to-end Robot Framework tests, and drive a live virtual environment (real Obsidian + this plugin + the Bridge's host + mock Azure/arXiv). Use to test a change in the real app, to check a bug on desktop, tablet or Boox (instant ink), to reproduce a user report, or when asked to run, add or fix Robot tests (robot/).
---

# Robot tests: the live test environment

`robot/` is a self-contained environment: real Obsidian (headless, no X server), the plugin built from
this working tree, the Bridge's control code on the JVM (`E2eServer.kt`, the Boox firmware replaced by a
report), and mock Azure / arXiv / Hugging Face. Robot suites drive it with real pen and touch events.
`robot/README.md` has the full documentation; `robot/DESIGN.md` explains the design.

## 1. Set up (once per checkout)

```bash
test -f robot/.env/env.json || robot/bin/setup        # about 2.5 GB, several minutes the first time
```

Without Java/Android: `robot/bin/setup --no-bridge` (the Boox suite `D0_instant_ink` is then skipped).
It needs Linux x86-64 with `apt-get`, Python 3.10+ and Node 20+; no root.

## 2. Run tests

```bash
robot/bin/run                                       # everything, about 11 minutes
robot/bin/run -i smoke                              # a quick check that the environment and plugin work
robot/bin/run -i smoke -i core                      # what CI runs on pull requests
robot/bin/run robot/suites/60_transcription.robot   # one area
robot/bin/run -t "Scribbling*" robot/suites/30_gestures_erasers.robot   # one test, by name (wildcards work)
robot/bin/run --profile tablet robot/suites/20_pen_tools.robot          # a desktop suite on another device
```

- Every run builds the plugin (`npm run build`) and the Bridge first; `--no-build` skips that.
- Run long runs in the background and wait for them; they print a line per test.
- Tests in a suite run in order and share an environment (and the open page); the suite setup runs for `-t` too.
- The exit code is the number of failed tests. `known-issue` tests are skipped while they fail.

Pick the suites for what changed:

| Change in | Suites |
|---|---|
| ink pages, names, folders, daily notes, matching up | `10_ink_pages` |
| pens, shapes, text boxes, lasso, the pen card | `20_pen_tools`, `30_gestures_erasers` |
| gestures, erasers, side button, palm rejection | `30_gestures_erasers` |
| commands | `35_commands`, `00_smoke` (the exact list of commands) |
| pages, paper, overview, page turns | `40_pages` |
| saving, the file format, migration, embeds | `50_files` |
| transcription, the text page, Azure | `60_transcription`, `61_recognition_errors` |
| recognition on the device (`core/handwriting`, `localRecognizer.ts`, the worker) | `62_on_device`, `D1_boox_on_device` (both also with `--offline`) |
| PDF and image annotation, export | `70_pdf` |
| arXiv / Hugging Face papers | `80_papers` |
| flowcharts, libraries, Mermaid | `90_diagrams` |
| the settings tab, the setup assistant | `B0_settings_setup` |
| tablet layout, e-ink, the toolbar's fit | `C0_tablet_eink` |
| instant ink (`fastInkBridge.ts`) or the Bridge app (`android/`) | `D0_instant_ink` |
| plugin load/unload, speed | `E0_lifecycle_perf` |

## 3. Read the results

Results go to `robot/results/<time>/`, and `robot/results/latest` points to the newest run.

- The console shows each test's PASS/FAIL and the failure message.
- `output.xml` is machine-readable: `grep -B2 -A8 'status="FAIL"' robot/results/latest/output.xml`.
- `log.html` has every keyword, and for a failed test a screenshot, the page errors, the vault files it
  changed and the page's state (`__t.pageInfo()`). Failure screenshots are also saved under `failures/`
  in the run's folder: look at them with the Read tool.
- Process logs of the last environment: `robot/.env/run/logs/{obsidian,azure,papers,bridge}.log`.

## 4. Explore live (reproduce a bug, try a change, write a test)

```bash
robot/bin/env up --profile boox            # desktop | tablet | boox; leaves it running
robot/bin/env status                       # the profile, open file, page facts, error count
robot/bin/env cmd ink-notebook:new-page    # any command id
robot/bin/env pen 100,150 200,180 300,150  # a pen stroke in page coordinates (--side: side button; --client: window coordinates)
robot/bin/env eval '__t.pageInfo()'        # any JavaScript in Obsidian's window, printed as JSON
robot/bin/env shot                         # a screenshot (path printed; look at it with the Read tool)
robot/bin/env firmware                     # (boox) the Bridge's last request to the firmware
robot/bin/env errors                       # page errors since start
robot/bin/env logs bridge                  # the end of a process's log
robot/bin/env open "Ink/Attachments/Untitled.ink.md"
robot/bin/run --reuse robot/suites/40_pages.robot   # run suites against it, fast; it keeps running
robot/bin/env down                         # stop it when done
```

In `eval`: `app` (Obsidian), `__obsidian` (Obsidian's API module), and `__t` helpers: `plugin()`, `leaf()`,
`view()`, `surface()` (the open ink page's surface: `page`, `tools`, `document`), `pageInfo()`, `read(path)`,
`waitFor(fn)`, `toClient(x, y)`. Async code works: `robot/bin/env eval 'async () => { … }'`.

After changing plugin code while an environment is up: `npm run build`, then reload the plugin
(`robot/bin/env eval 'app.plugins.disablePlugin("ink-notebook").then(() => app.plugins.enablePlugin("ink-notebook"))'`)
or start the environment again.

## 5. Write tests

Copy the shape of a suite in `robot/suites/`: `Resource ../resources/common.resource`, `Library InkNotebook`
if needed, `Suite Setup Open Test Environment` (or `Open Test Environment    boox`), `Test Teardown Finish Test`,
`Test Timeout 2 minutes`, and `Test Tags` with `core` and the area.

- Find keywords in `robot/libraries/*.py` (each keyword is a method with `@keyword`; the name is the
  method's name with spaces) and in `robot/resources/common.resource`.
- Check outcomes the user would see or that the plugin saves: `Page Should Have    strokes=2`,
  vault files, views, notices, the firmware's requests, not the internals.
- Add keywords to the library of their area (`Ink` for input, `InkNotebook` for features, `Bridge` for the
  firmware, `Obsidian` for Obsidian itself).
- `Finish Test` closes dialogs: keep checks that need an open dialog in one test.
- Fingers within 700 ms of the pen count as a palm: `Sleep    0.8s` before a gesture.
- A bug that isn't fixed yet: a test tagged `known-issue` with the bug in its `[Documentation]`.
- A new command must be added to the list in `00_smoke` ("Every Command Is Registered").

## 6. Debug a failure

1. Read the failure message and the failure screenshot in `robot/results/latest/failures/`.
2. Run the test alone (`-t`), or bring up the environment (`env up`), and repeat the steps with `env` commands.
3. Check `env errors` and the process logs.
4. Decide whether the test or the plugin is wrong; say which when reporting. Don't loosen a test to hide a plugin bug: tag it `known-issue` and report the bug.

Ports: DevTools 9250, mock Azure 18765, mock arXiv 18769, the Bridge 47613. If one is taken the
environment says which: an environment left running (`robot/bin/env down`) or a process of someone
else's. Don't kill processes you didn't start.
