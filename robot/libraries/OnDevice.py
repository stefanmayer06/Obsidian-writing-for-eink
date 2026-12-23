"""Keywords for handwriting recognition on the device: the real model, handwriting it can read, what was read
and how fast, and that nothing was sent anywhere.

There is no stand-in here: the model reads what is written. The handwriting is a single-stroke script font
(`e2e/scripts/handwriting.mjs`), tidier than most people's; `INK_LINES` gives a page of somebody's real one.
"""

from __future__ import annotations

import http.server
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from robot.api import logger
from robot.api.deco import keyword, library
from robot.utils import timestr_to_secs

from inkenv import paths
from inkenv.bridge import Firmware
from inkenv.input import Pen
from inkenv.session import current

MODEL = f"http://127.0.0.1:{paths.MODEL_PORT}/model"
#: handwritten lines: the first baseline and the distance between lines, in page units
TOP, PITCH = 170, 62


def _secs(t) -> float:
    return timestr_to_secs(t) if isinstance(t, str) else float(t)


def _pack() -> Path:
    source = (paths.REPO / "src/core/handwriting/pack.ts").read_text()
    version = re.search(r"PACK_VERSION = (\d+)", source).group(1)
    return paths.REPO / "models" / f"handwriting-{version}.pack"


def _ink(lines: list[dict]) -> list:
    """Strokes (flat [x, y, pressure, …]) of each line {text, x, y, seed}."""
    js = (
        "const { handwriting } = await import(process.argv[1]); const lines = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        " process.stdout.write(JSON.stringify(lines.map((l) => handwriting(l.text, { x: l.x, y: l.y, size: 1.5, seed: l.seed, spacing: 1.1 }).strokes)));"
    )
    script = str(paths.REPO / "e2e/scripts/handwriting.mjs")
    out = subprocess.run(["node", "-e", f"(async () => {{ {js} }})()", script], input=json.dumps(lines), capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def _distance(a, b) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def _plain(md: str) -> str:
    """Only the words of a text page: no frontmatter, markers, figures, lists, headings."""
    for pattern, flags in ((r"\A---\n.*?\n---\n", re.S), (r"%%.*?%%", re.S), (r"```.*?```", re.S), (r"^>.*$", re.M), (r"^\s*(#+|[-*]( \[.\])?|\d+\.)\s", re.M)):
        md = re.sub(pattern, " ", md, flags=flags)
    return " ".join(md.split())


@library(scope="GLOBAL", auto_keywords=False)
class OnDevice:
    """Recognition on this device, with its real model.

    `Use Recognition On This Device` sets a suite up. `Write Text With The Pen` writes readable handwriting
    with pen events, `Put Notebook On Pages` puts a whole notebook there at once. `Wait Until Everything Is
    Read`, `Get Reading Stats` and `Get Accuracy` say what the model made of it; `Watch Requests` and `No
    Request Should Have Been Made` that it stayed on the device.
    """

    def __init__(self) -> None:
        self._server: http.server.ThreadingHTTPServer | None = None
        self._downloads = 0
        self._damaged = False
        self._busy: list[subprocess.Popen] = []

    # ------------------------------------------------------------------ the model
    @keyword
    def serve_handwriting_model(self, damaged: bool = False) -> None:
        """Serve the model of this tree as GitHub does (`damaged`: with one bit changed), and have Ink Notebook
        download it from there."""
        self._damaged = bool(damaged)
        if self._server is None:
            library = self
            data = _pack().read_bytes()

            class Handler(http.server.BaseHTTPRequestHandler):
                def do_GET(self) -> None:  # noqa: N802 – the name http.server calls
                    library._downloads += 1
                    body = bytearray(data)
                    if library._damaged:
                        body[len(body) // 2] ^= 1
                    self.send_response(200)
                    self.send_header("content-type", "application/octet-stream")
                    self.send_header("content-length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

                def log_message(self, *args) -> None:
                    pass

            self._server = http.server.ThreadingHTTPServer(("127.0.0.1", paths.MODEL_PORT), Handler)
            self._server.daemon_threads = True
            threading.Thread(target=self._server.serve_forever, daemon=True).start()
        current().eval("(url) => { __t.plugin().localOcr.urls = [url]; return true; }", MODEL)

    @keyword
    def stop_serving_handwriting_model(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
        self._server = None
        self._downloads = 0

    @keyword
    def get_model_downloads(self) -> int:
        """How often the model was downloaded from the local server."""
        return self._downloads

    @keyword
    def use_recognition_on_this_device(self) -> None:
        """Choose recognition on this device and get its model, as the settings do; no Azure key is left."""
        s = current()
        s.settings({"recognition": "local", "azureKey": "", "azureEndpoint": ""})
        self.serve_handwriting_model()
        s.eval("async () => { const p = __t.plugin(); await p.localOcr.download(); p.recognitionChanged(); return true; }")
        self.stop_serving_handwriting_model()

    # ------------------------------------------------------------------ handwriting
    @keyword
    def get_notebook_text(self) -> list:
        """The notebook of the tests: six pages, each a list of lines ('' leaves a line out)."""
        return json.loads((paths.FIXTURES / "handwriting/notebook.json").read_text())

    @staticmethod
    def _lines(lines, seed: int, first: int = 0) -> list[dict]:
        return [{"text": t, "x": 95, "y": TOP + (first + i) * PITCH, "seed": int(seed) * 100 + first + i} for i, t in enumerate(lines) if t]

    @keyword
    def write_text_with_the_pen(self, lines: list, first: int = 0, seed: int = 1, rest="1.4s") -> dict:
        """Write lines of text with pen events, resting after each as one does. On a Boox the firmware's pen
        reader reports every pen-down first, as it would. Returns the strokes written and the time they took."""
        s = current()
        pen = Pen(s)
        fw = Firmware(s) if s.env.profile.bridge else None
        t0 = time.time()
        n = 0
        for strokes in _ink(self._lines(lines, seed, int(first))):
            for flat in strokes:
                pts = [(flat[i], flat[i + 1]) for i in range(0, len(flat) - 2, 12)] + [(flat[-3], flat[-2])]
                pen.stroke(pts, before_down=(lambda c: fw.pen_down(*c)) if fw else None)
                n += 1
            time.sleep(_secs(rest))
        return {"strokes": n, "seconds": round(time.time() - t0, 1)}

    def _put(self, index: int, strokes: list) -> None:
        current().eval(
            """({ index, strokes }) => {
                const s = __t.surface();
                while (s.document.pages.length <= index) s.addPage('end');
                s.goTo(index);
                const p = s.page;
                const add = strokes.map((pts) => ({ id: `t${Math.random().toString(36).slice(2, 11)}`, pen: 'fountain', color: '#000000', width: 1.8, pts: Float32Array.from(pts) }));
                s.commitPage({ ...p, strokes: [...p.strokes, ...add] }, 'all');
                return true;
            }""",
            {"index": index, "strokes": strokes},
        )

    @keyword
    def put_text_on_page(self, page: int, lines: list, first: int = 0, seed: int = 1) -> None:
        """Put handwritten lines on a page (1 = the first; added if there is none yet) in one change."""
        self._put(int(page) - 1, [st for line in _ink(self._lines(lines, seed, int(first))) for st in line])

    @keyword
    def put_cell_drawing_on_page(self, page: int = 1) -> None:
        """A drawing below three lines of text: a cell with a centre, and two lines pointing at them."""
        import math

        def loop(cx, cy, rx, ry):
            return [v for a in (k * 0.08 for k in range(81)) for v in (cx + rx * math.cos(a) + 1.5 * math.sin(3 * a), cy + ry * math.sin(a) + 1.5 * math.cos(2 * a), 0.5)]

        def line(x1, y1, x2, y2):
            return [v for i in range(30) for v in (x1 + (x2 - x1) * i / 29, y1 + (y2 - y1) * i / 29 + math.sin(i / 3), 0.5)]

        self._put(int(page) - 1, [loop(400, 720, 230, 170), loop(400, 720, 70, 60), line(440, 690, 760, 600), line(600, 820, 760, 880)])

    @keyword
    def put_real_handwriting_on_page(self, page: int, file: str) -> list:
        """Real pen strokes from a JSON file ([{"text": …, "strokes": [[[x, y], …], …]}, …]), line by line in
        the size of the page's writing; returns what they say. No such file is part of the repository."""
        lines = json.loads(Path(file).read_text())
        ink = []
        for i, line in enumerate(lines):
            pts = [p for st in line["strokes"] for p in st]
            xs, ys = [p[0] for p in pts], sorted(p[1] for p in pts)
            k = min(840 / (max(xs) - min(xs)), 26 / (ys[int(0.9 * len(ys))] - ys[int(0.1 * len(ys))]))
            mid = ys[len(ys) // 2]
            ink += [[v for x, y in st for v in (80 + (x - min(xs)) * k, 160 + i * PITCH + (y - mid) * k, 0.5)] for st in line["strokes"]]
        self._put(int(page) - 1, ink)
        return [line["text"] for line in lines]

    # ------------------------------------------------------------------ reading
    @keyword
    def wait_until_everything_is_read(self, timeout="120s") -> None:
        """The pen rests, then what is on the open page is read."""
        time.sleep(1.5)
        current().eval(
            "async (ms) => { const o = __t.plugin().ocr; await __t.waitFor(async () => { await o.settled(); await __t.sleep(400); return o.reading.size === 0; }, ms, 'the handwriting to be read'); return true; }",
            _secs(timeout) * 1000,
        )

    @keyword
    def get_reading_stats(self) -> dict:
        """Lines the model has read since the plugin started, and the time they took (ms, and ms per line)."""
        return current().eval("(() => { const s = __t.plugin().localOcr.stats; return { lines: s.lines, ms: s.ms, each: s.lines ? Math.round(s.ms / s.lines) : 0 }; })()")

    @keyword
    def forget_what_was_read(self) -> None:
        """Nothing is read yet and the model is not running, as if the notebook came from another device."""
        current().eval(
            """async () => {
                const p = __t.plugin();
                await __t.view().save?.();
                await p.ocr.settled();
                p.localOcr.stop();
                p.ocr.cache.clear();
                p.ocr.plans.clear();
                p.localOcr.stats.lines = p.localOcr.stats.ms = 0;
                return true;
            }"""
        )

    @keyword
    def time_flipping_to_text_page(self, timeout="60s") -> int:
        """Press the toolbar's text page button; the time (ms) until the text page is on screen."""
        return current().eval(
            """async (timeout) => {
                document.querySelectorAll('.notice').forEach((n) => n.remove());
                const t0 = performance.now();
                document.querySelector('.workspace-leaf.mod-active .ink-tb-text').click();
                while (__t.view()?.getViewType() !== 'markdown') {
                    if (performance.now() - t0 > timeout) throw new Error('the text page did not open');
                    await new Promise((r) => setTimeout(r, 5));
                }
                return Math.round(performance.now() - t0);
            }""",
            _secs(timeout) * 1000,
        )

    @keyword
    def wait_until_notebook_is_text(self, ink_path: str, timeout="180s") -> float:
        """Wait until every line of the ink page is on its text page; returns the seconds waited."""
        t0 = time.time()
        current().wait_for(
            "(d) => { const p = __t.plugin(); return p.sync.status.get(d)?.state === 'idle' && !p.settings.queue.includes(d); }",
            _secs(timeout),
            ink_path,
            what=f"{ink_path} to be read completely",
        )
        return round(time.time() - t0, 1)

    @keyword
    def get_accuracy(self, written, text_page: str) -> dict:
        """How much of what was written the text page says: the percentage of ``chars`` and ``words`` right."""
        flat = [t for line in written for t in (line if isinstance(line, list) else [line])]
        truth = _plain("\n".join(flat))
        got = _plain(current().eval("(p) => __t.read(p)", text_page))
        t, g = truth.split(), got.split()
        result = {"chars": round(100 * (1 - _distance(truth, got) / len(truth)), 1), "words": round(100 * (1 - _distance(t, g) / len(t)), 1)}
        logger.info(f"written: {truth}\nread:    {got}\n{result}")
        return result

    @keyword
    def read_selected_strokes_as_text(self, above: float) -> list:
        """The lasso's *To text* for the strokes that begin above a height of the page; returns its text boxes."""
        return current().eval(
            """async (y) => {
                const s = __t.surface();
                s.selection = { ...s.selection, strokes: new Set(s.page.strokes.filter((x) => x.pts[1] < y).map((x) => x.id)) };
                await __t.plugin().selectionToText(__t.view());
                return s.page.texts.map((t) => t.text);
            }""",
            float(above),
        )

    @keyword
    def wait_until_what_was_read_is_saved(self, timeout="30s") -> None:
        """What was read is saved together, some seconds later."""
        current().wait_for("!__t.plugin().ocr.cacheDirty", _secs(timeout), what="the readings to be saved")
        time.sleep(0.5)

    @keyword
    def leave_the_app(self) -> None:
        """Obsidian goes to the background (its page is hidden), as when another app is opened on a tablet."""
        current().eval(
            """async () => {
                Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
                Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => 'hidden' });
                document.dispatchEvent(new Event('visibilitychange'));
                await __t.sleep(500);
                return true;
            }"""
        )

    @keyword
    def sync_ink_page_again(self, ink_path: str) -> dict:
        """Make the text page once more, as if it was never made; returns what is ``pending`` and the stats."""
        return current().eval(
            """async (d) => {
                const p = __t.plugin();
                p.sync.forget(d);
                const r = await p.sync.syncInkToText(app.vault.getAbstractFileByPath(d), { network: true });
                return { pending: r.pending, lines: p.localOcr.stats.lines, installed: p.localOcr.installed };
            }""",
            ink_path,
        )

    # ------------------------------------------------------------------ nothing leaves the device
    @keyword
    def watch_requests(self) -> None:
        """From now on, keep every request the window makes: fetch, XMLHttpRequest, WebSocket, beacons, and
        Obsidian's requestUrl (which the main process sends)."""
        current().eval(
            """() => {
                if (window.__requests) { window.__requests.length = 0; return true; }
                window.__requests = [];
                const note = (url) => { if (/^(https?|wss?):/.test(String(url))) window.__requests.push(String(url)); };
                const { ipcRenderer } = window.require('electron');
                const send = ipcRenderer.send.bind(ipcRenderer);
                ipcRenderer.send = (channel, ...args) => {
                    if (channel === 'request-url') note(args.map((a) => a?.url ?? a).find((a) => /^https?:/.test(String(a))));
                    return send(channel, ...args);
                };
                const { fetch, WebSocket } = window;
                window.fetch = (r, ...a) => (note(r?.url ?? r), fetch(r, ...a));
                const open = XMLHttpRequest.prototype.open;
                XMLHttpRequest.prototype.open = function (method, url, ...a) { note(url); return open.call(this, method, url, ...a); };
                const beacon = navigator.sendBeacon.bind(navigator);
                navigator.sendBeacon = (url, ...a) => (note(url), beacon(url, ...a));
                window.WebSocket = class extends WebSocket { constructor(url, ...a) { note(url); super(url, ...a); } };
                return true;
            }"""
        )

    @keyword
    def get_requests(self) -> list:
        """The requests seen since `Watch Requests`, without the Bridge's socket on this device."""
        bridge = f"ws://127.0.0.1:{paths.BRIDGE_PORT}"
        return [u for u in current().eval("window.__requests ?? null") if not u.startswith(bridge)]

    @keyword
    def no_request_should_have_been_made(self) -> None:
        requests = self.get_requests()
        if requests:
            raise AssertionError("requests were made:\n" + "\n".join(sorted(set(requests))))

    @keyword
    def cut_the_network(self) -> bool:
        """With ``robot/bin/run --offline``: take the network away and wait until Obsidian knows (returns
        True). Without it the network stays; the requests are watched all the same."""
        interface = os.environ.get("INK_ROBOT_OFFLINE_IF")
        if not interface:
            return False
        subprocess.run(["ip", "link", "set", interface, "down"], check=True)
        current().wait_for("!navigator.onLine", 10, what="Obsidian to notice that it is offline")
        return True

    @keyword
    def bring_the_network_back(self) -> None:
        """(``--offline``) The interface that leads nowhere is up again, for the next suite's download."""
        interface = os.environ.get("INK_ROBOT_OFFLINE_IF")
        if interface:
            subprocess.run(["ip", "link", "set", interface, "up"], check=True)
            subprocess.run(["ip", "route", "replace", "default", "via", "10.9.9.1"], check=True)

    # ------------------------------------------------------------------ is the window free?
    @keyword
    def start_measuring_blocks(self) -> None:
        """Keep how long the window is blocked from now on (its tasks of more than 50 ms)."""
        current().eval(
            """() => {
                if (!window.__long) {
                    window.__long = [];
                    window.__longObserver = new PerformanceObserver((l) => l.getEntries().forEach((e) => window.__long.push(Math.round(e.duration))));
                    window.__longObserver.observe({ entryTypes: ['longtask'] });
                }
                window.__longObserver.takeRecords();
                window.__long.length = 0;
                return true;
            }"""
        )

    @keyword
    def get_longest_block(self) -> int:
        """The longest time (ms) the window was blocked since `Start Measuring Blocks` (0: never over 50)."""
        time.sleep(0.2)
        return current().eval("Math.max(0, ...window.__long)")

    @keyword
    def start_measuring_pen_delay(self) -> None:
        """Keep how long each pen event waits from when it happened until the page gets to it (what blocks the
        window shows here; what handling it costs is `Start Measuring Pen Moves`)."""
        current().eval(
            """() => {
                window.__stopDelay?.();
                window.__delays = [];
                const seen = (e) => {
                    if (e.pointerType === 'pen') window.__delays.push([performance.now() - e.timeStamp, __t.plugin().ocr.reading.size > 0]);
                };
                // raw updates: unlike pointermove they do not wait for the next frame (Ink Notebook draws with them)
                const types = ['pointerdown', 'pointerrawupdate', 'pointerup'];
                types.forEach((t) => window.addEventListener(t, seen, { capture: true }));
                window.__stopDelay = () => { types.forEach((t) => window.removeEventListener(t, seen, { capture: true })); window.__stopDelay = null; };
                return true;
            }"""
        )

    @keyword
    def stop_measuring_pen_delay(self, while_reading: bool = False) -> dict:
        """The waits (ms) since `Start Measuring Pen Delay`: n, median, p95, p99, max. ``while_reading``: only
        of the events that came while handwriting was being read."""
        return current().eval(
            """(reading) => { window.__stopDelay?.(); const a = (window.__delays ?? []).filter((d) => !reading || d[1]).map((d) => d[0]).sort((x, y) => x - y);
                const at = (q) => Math.round(10 * a[Math.min(a.length - 1, Math.floor(a.length * q))]) / 10;
                return { n: a.length, median: at(0.5), p95: at(0.95), p99: at(0.99), max: at(1) }; }""",
            bool(while_reading),
        )

    @keyword
    def keep_processors_busy(self, per_core: int = 3) -> int:
        """Other programs take the processors, `per_core` for each core: everything here takes a multiple of
        the time, as on a slower device. Returns how many run; end them with `Leave Processors Alone`."""
        self.leave_processors_alone()
        count = int(per_core) * len(os.sched_getaffinity(0))
        self._busy = [subprocess.Popen([sys.executable, "-c", "while True: pass"]) for _ in range(count)]
        return count

    @keyword
    def leave_processors_alone(self) -> None:
        for p in self._busy:
            p.kill()
            p.wait()
        self._busy = []
