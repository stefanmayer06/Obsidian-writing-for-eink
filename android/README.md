# Ink Notebook Bridge

The Android app that gives Ink Notebook **instant ink on Onyx Boox tablets**: while you write on an ink page in Obsidian, the Boox firmware draws the stroke straight onto the e‑ink screen, the same way the Boox Notes app does, so there is no lag. Ink Notebook still receives the pen as always, records the stroke and draws it itself once you pause.

A plugin can't do this on its own, because the firmware's pen drawing is only reachable from Android code. Why, and how it fits together: [docs/boox-fast-ink-plan.md](../docs/boox-fast-ink-plan.md).

## How it works

- **The overlay.** A foreground service puts a transparent window over the whole screen, system bars included, that takes **no touches** (`FLAG_NOT_TOUCHABLE`, opacity 0.2 so Android 12+ passes touches through). Obsidian gets the pen and fingers exactly as before. (Laid out clear of the system bars, as Android does by default, it would leave a strip of the screen where the firmware cannot draw.)
- **The firmware drawing.** The window hosts Onyx's `TouchHelper` (public SDK `com.onyx.android.sdk:onyxsdk-pen`, SurfaceFlinger mode `FEATURE_SF_TOUCH_RENDER`). It reads the pen directly and has the firmware draw the stroke, limited to the ink page (`setLimitRect`) minus the plugin's toolbars and cards (exclude rects), with the selected pen's style, width and colour.
- **The plugin comes with the app.** The two halves are built together and have to match: the app carries the Ink Notebook build of the same CI run, reads which build a vault has (every build names itself inside `main.js`), says at the top of its screen whether they match, and puts its own copy into the vault at a tap (`PluginBundle.kt`). Nothing else makes the plugin follow the app: a test build keeps the plugin's version number, so BRAT sees nothing new.
- **Never an empty list of parts left out.** Onyx's SDK does nothing when given an empty list (`RawInputReader.setExcludeRect`): what was left out before stays left out, in its pen reader and in the firmware, and the page keeps a dead spot where a card was open. So when nothing is left out the firmware is given one rectangle of 2×2 px at the corner of the drawing area (`excludeForFirmware` in `Firmware.kt`).
- **Only on request.** The firmware draws only while the plugin holds a lease (it renews it every few seconds while an ink page is on screen) and the pen tool is selected. Otherwise it is paused and the tablet behaves as if the app weren't there.
- **Only with the pen over the page.** While the firmware draws, the panel is in its handwriting mode and does not keep up with Obsidian's own screen: a tool change, a pen card or a new page would show late. So the firmware pauses (`setRawDrawingRenderEnabled(false)`, which leaves that mode) the moment the pen hovers over a toolbar or card, anything else is pressed (the plugin reports a press the moment it starts), the toolbars or pen change, or the page changes; it draws again on the pen's next hover over the page, which always comes before the pen touches it. The ink view around the page (the grey margin) counts as the page here: the pen moving there never pauses the firmware. It is never switched on while the pen touches (the pen reader's own thread says when it does): switched on mid-stroke, the firmware would not draw that stroke and the panel would stop showing Obsidian's drawing of it. After the pen only hovered over a toolbar, it draws again the moment the pen is back over the page. After a press there (the plugin reports it, and the pen reader's hover reports pause while the pen touches) it waits for the plugin's message that includes the press's result (the new pen), at most 0.4 s. The rules are in `InkGate.kt`.
- **Strokes the firmware did not draw.** The plugin sends each pen-down at once, dated by the pen event itself (not by when JavaScript got to it). If the firmware's pen reader reports no pen-down at that moment, the firmware is not drawing that stroke: it pauses at once, so the panel shows Obsidian's own drawing of the stroke instead of nothing (`StrokeCheck.kt`). Only strokes that start on the page count: off the page no ink stays, so the firmware not drawing there is no reason to pause. The app's screen counts these strokes and shows where the last one was.
- **Control channels.**
  - The plugin connects to a WebSocket on `127.0.0.1:47613`, which only accepts Obsidian's origins.
  - If Obsidian's WebView doesn't allow that, the plugin writes `<vault>/.obsidian/plugins/ink-notebook/bridge/state.json` and the app reads it as soon as the system reports it written, and in any case checks it 40× a second while an ink page is open.
  - Either way the app reports back in `bridge/status.json`.
- **Position.** Rectangles arrive in CSS pixels: the page's part on screen (the firmware's drawing area), the ink view around it, and the parts its cards cover. The plugin also reports where Obsidian's window is on the screen: Android gives every pen and finger event its screen position as well as its window position, so `screenX − clientX` is where the window starts. The app converts with the device pixel ratio and that position less where its own overlay starts, so the drawing area is exact from the start and nothing is measured from strokes. The plugin checks those screen positions first (events spread over the window must agree; some WebViews count them in device pixels). The window's size comes first, though: the app knows the screen's status and navigation bars, and a full-screen window's size fits exactly one layout (the whole screen, below the status bar, above the navigation bar, or both). The events decide only when the size fits none (a split screen). Pen-downs only check it: if the firmware's are all shifted by the same amount (its pixels counting from somewhere other than the overlay's corner), that shift is taken over once and kept for that screen size. For older Ink Notebook versions, which report neither, the offset and scale are measured from the first pen‑downs as before, and the app's *Position* line says to update Ink Notebook.
- **Not ink after all.** When a stroke turns out not to be ink (a tap on a link, hold‑to‑snap, scribble‑erase), or the page changes (undo, erasing, a page turn), the plugin bumps a counter and the firmware pauses, so the panel shows Obsidian's page.

The approach of an overlay plus `TouchHelper` in SurfaceFlinger mode was shown to work over other apps (including Obsidian plugins) by [Boox Rapid Draw](https://github.com/sergeylappo/boox-rapid-draw) by Sergey Lappo (MIT). This app follows it, adding the control channel, regions, pens and lease.

## Install and set up

1. Download `ink-notebook-bridge.apk` from the [releases](https://github.com/stefanmayer06/Obsidian-writing-for-eink/releases) on the Boox and install it. Unfreeze it if the launcher shows a snowflake on it.
2. Open it and allow:
   - **Display over other apps**
   - **Access to files**, which it uses to find the vault's control file. The vault must be in the device storage, not in Obsidian's app storage.
   - **No battery limits**, so that the tablet does not stop the Bridge to save battery. A Boox that does kills it without warning, and the firmware's drawing is never switched off: the pen still draws, but the screen shows nothing else until the tablet leaves that mode by itself ([#45](https://github.com/stefanmayer06/Obsidian-writing-for-eink/issues/45)). The Bridge starts without it too, for tablets that do not offer it.
   - Optionally, the notification.
3. Tap **Start the Bridge**. It starts again by itself after a restart.
   - **Test instant ink (30 s)** turns the firmware drawing on over the whole screen without Obsidian. If the ink follows the pen with no lag there, the firmware path works on your tablet. The status shows how many pen hovers and strokes the firmware's pen reader reported.
4. If the app's screen says *Ink Notebook in … is older than this Bridge*, tap **Update Ink Notebook in the vault** and restart Obsidian (close it in the app switcher and open it again). Do this after every update of the app; once done the first time, the app does it by itself when it starts.
5. In Obsidian, open an ink page. *Settings → Ink Notebook → Instant ink on Boox* shows *Connected*, the plugin's build, and how the page was placed on screen (*from Obsidian's window size*). The app's screen shows the same, and under *In Obsidian (the last ink page)* what the firmware was asked to draw on and which strokes it did not draw, and why.

## Build

```bash
npm run build                                   # the plugin: main.js and build-id.txt at the repository's root
cd android && ./gradlew testDebugUnitTest assembleRelease
```

The app packs the plugin build found at the repository's root (`packPlugin` in `app/build.gradle.kts`). Without one it is built without a plugin and offers none.

Release builds are signed with the key in `BRIDGE_KEYSTORE` / `BRIDGE_KEYSTORE_PASSWORD` / `BRIDGE_KEY_ALIAS` / `BRIDGE_KEY_PASSWORD` when set. Otherwise they use the fixed test key `app/test-signing.jks`. It is public on purpose, so every test build installs over the previous one; set the secrets for real releases. CI builds the APK and attaches it to every release (`.github/workflows/release.yml`).

### Tests without a Boox

- `./gradlew testDebugUnitTest` covers the plugin the app carries (which build a vault has, never an older one over a newer, installing into a plugin folder), the protocol, the placement (from Obsidian's window, and measured for older plugins), when the firmware may draw (`InkGateTest`), strokes it did not draw (`StrokeCheckTest`), vault discovery and the real WebSocket server (origins). It also checks the plugin's actual message (`app/src/test/resources/plugin-message.json`, which `tests/fastInk.test.ts` checks from the plugin side).
- The Robot tests with the `boox` profile (`robot/suites/D0_instant_ink.robot`, see `robot/README.md`) run the real plugin in real Obsidian, playing a Boox (Android, tablet layout, e-ink, a status bar above the window), against this app's real control code on the JVM (`E2eServer.kt`), with the firmware replaced by a report of what it would be asked and a second connection playing its pen reader. They cover the placement from Obsidian's window (before any stroke, and confirmed by the first), the drawing area being the page and not the grey around it, cards left out, toolbar presses reported before the tool changes, strokes the firmware did not draw, tools, pens, zoom, Obsidian modals and sidebars, clearing on hold‑to‑snap, and stopping when the plugin goes away.

What only a Boox can show is the firmware actually drawing, and whether its power manager leaves the Bridge running (*No battery limits*). The app's own screen (`MainActivity`) is not covered by these tests.

## Licence

MIT (see `LICENSE`). It is a separate program from the plugin, which talks to it over a socket or a file. The Onyx SDK it bundles is Onyx's, published for third‑party apps on `repo.boox.com`.
