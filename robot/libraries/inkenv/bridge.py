"""The Bridge side: a firmware pen reader that talks to the Bridge's host.

The Bridge's host (`E2eServer.kt`: the real ControlSocket, Protocol, Calibration, firmware request and
StrokeCheck, with the Boox firmware replaced by a report) broadcasts every request the firmware would get
as `{"type": "firmware-test", …}`. This reader is a second WebSocket client, opened inside Obsidian's
window (whose origin the Bridge accepts). It keeps those reports in `window.__fw` and sends pen-downs as
the firmware's pen reader would report them, in screen pixels.
"""

from __future__ import annotations

import time

from . import paths

_OPEN = """(port) => new Promise((resolve, reject) => {
    if (window.__fwSocket && window.__fwSocket.readyState === 1) return resolve(true);
    window.__fw = window.__fw || [];
    const ws = new WebSocket(`ws://127.0.0.1:${port}`);
    ws.onopen = () => { window.__fwSocket = ws; resolve(true); };
    ws.onerror = () => reject(new Error('the Bridge host does not answer on ' + port));
    ws.onmessage = (e) => {
        try {
            const m = JSON.parse(e.data);
            if (m.type === 'firmware-test') { m.at = Date.now(); window.__fw.push(m); if (window.__fw.length > 400) window.__fw.shift(); }
        } catch {}
    };
})"""


class Firmware:
    def __init__(self, session) -> None:
        self.s = session

    def connect(self) -> None:
        self.s.eval(_OPEN, paths.BRIDGE_PORT)

    def last(self) -> dict | None:
        self.connect()
        return self.s.eval("(window.__fw || [])[(window.__fw || []).length - 1] ?? null")

    def wait(self, js_predicate: str, timeout: float = 5) -> dict:
        """Wait for a firmware request `m` with `js_predicate` true (JavaScript, e.g. `m.armed && m.exclude.length > 0`)."""
        self.connect()
        t0 = time.time()
        last = None
        while time.time() - t0 < timeout:
            last = self.s.eval(f"(() => {{ const m = (window.__fw || [])[(window.__fw || []).length - 1]; return m && ({js_predicate}) ? m : null; }})()")
            if last:
                return last
            time.sleep(0.1)
        raise AssertionError(f"the Bridge's firmware request never matched `{js_predicate}`; last: {self.last()}")

    def pen_down(self, client_x: float, client_y: float) -> None:
        """The firmware's pen reader reports a pen-down at a window point (sent in screen pixels)."""
        self.connect()
        prof = self.s.env.profile
        self.s.eval(
            "([x, y]) => { window.__fwSocket.send(JSON.stringify({ type: 'raw-test', x, y, t: Date.now() })); return true; }",
            [client_x * prof.dpr, (client_y + prof.status_bar) * prof.dpr],
        )
