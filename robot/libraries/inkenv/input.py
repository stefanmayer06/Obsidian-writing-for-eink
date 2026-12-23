"""Pen and touch input, as a tablet sends it.

The pen goes through Chrome's input pipeline (CDP `Input.dispatchMouseEvent` with `pointerType: "pen"`,
pressure and buttons), so Ink Notebook gets real, trusted pointer events. Fingers go through
`Input.dispatchTouchEvent`. Points are page coordinates of the open ink page unless said otherwise.

Android has two quirks the `boox` profile reproduces: the side button is only reported while the pen
hovers (a pen-down always says "left button"), and the eraser end is button 5 / buttons 32, which CDP
cannot send – that one is dispatched as a PointerEvent in the page.
"""

from __future__ import annotations

import math
import time
from typing import Iterable, Sequence

Point = Sequence[float]


def along(corners: Sequence[Point], step: float = 3) -> list[tuple[float, float]]:
    """Points every `step` units along a polyline."""
    out = [tuple(corners[0])]
    for (ax, ay), (bx, by) in zip(corners, corners[1:]):
        n = max(1, math.ceil(math.hypot(bx - ax, by - ay) / step))
        out += [(ax + (bx - ax) * k / n, ay + (by - ay) * k / n) for k in range(1, n + 1)]
    return out


def word(x: float, y: float, w: float, h: float) -> list[tuple[float, float]]:
    """A handwritten-looking "word": one connected zigzag."""
    n = max(8, round(w / 5))
    pts = [(x + w * i / n, y + h if i % 2 else y + h * 0.15) for i in range(n + 1)]
    return along(pts, 3)


def box(x: float, y: float, w: float, h: float) -> list[tuple[float, float]]:
    return along([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y + 2)], 4)


def circle(cx: float, cy: float, r: float, n: int = 48) -> list[tuple[float, float]]:
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]


def line(x1: float, y1: float, x2: float, y2: float, step: float = 4) -> list[tuple[float, float]]:
    return along([(x1, y1), (x2, y2)], step)


def wave(x: float, y: float, n: int = 30, dx: float = 8, amp: float = 20) -> list[tuple[float, float]]:
    return [(x + i * dx, y + math.sin(i / 3) * amp) for i in range(n)]


class Pen:
    def __init__(self, session) -> None:
        self.s = session

    def to_client(self, pts: Iterable[Point]) -> list[tuple[float, float]]:
        m = self.s.eval(
            "(() => { const s = __t.surface(); if (!s) return null; const r = s.el.getBoundingClientRect();"
            " return { l: r.left, t: r.top, k: s.view.scale, ox: s.view.ox, oy: s.view.oy }; })()"
        )
        if m is None:
            raise AssertionError("no ink page is open")
        return [(m["l"] + m["ox"] + x * m["k"], m["t"] + m["oy"] + y * m["k"]) for x, y in pts]

    def _send(self, kind: str, x: float, y: float, **kw) -> None:
        self.s.cdp.send("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "pointerType": "pen", **kw})

    def hover(self, x: float, y: float, buttons: int = 0) -> None:
        """The pen above the screen (pressure 0); `buttons=2` while the side button is held."""
        self._send("mouseMoved", x, y, buttons=buttons, force=0)

    def stroke(
        self,
        pts: Sequence[Point],
        page_coords: bool = True,
        side: bool = False,
        android_side: bool = False,
        hold_ms: float = 0,
        pressure: float | None = None,
        before_down=None,
    ) -> None:
        """One pen stroke. `side`: side button held (desktop: right button). `android_side`: held while
        hovering only, as Android reports it. `pressure`: fixed, else it varies along the stroke."""
        c = self.to_client(pts) if page_coords else [tuple(p) for p in pts]
        x0, y0 = c[0]
        if android_side:
            self.hover(x0 + 1, y0 + 1, buttons=2)
            self.hover(x0, y0, buttons=2)
            base = {"button": "left", "buttons": 1}
        else:
            self.hover(x0, y0)
            base = {"button": "right", "buttons": 2} if side else {"button": "left", "buttons": 1}
        if before_down:
            before_down(c[0])
        self._send("mousePressed", x0, y0, clickCount=1, force=pressure or 0.4, **base)
        for i, (x, y) in enumerate(c[1:], 1):
            self._send("mouseMoved", x, y, force=pressure or 0.35 + 0.4 * abs(math.sin(i / 4)), **base)
        if hold_ms:
            time.sleep(hold_ms / 1000)
        xe, ye = c[-1]
        self._send("mouseReleased", xe, ye, clickCount=1, force=0, **{**base, "buttons": 0})

    def tap(self, x: float, y: float, page_coords: bool = False) -> None:
        self.stroke([(x, y)], page_coords=page_coords)

    def eraser_end(self, pts: Sequence[Point], page_coords: bool = True) -> None:
        """A stroke with the pen's eraser end (button 5, buttons 32), dispatched as PointerEvents."""
        c = self.to_client(pts) if page_coords else [tuple(p) for p in pts]
        self.s.eval(
            """(pts) => {
                const el = __t.surface().el;
                const ev = (type, [x, y], extra = {}) => el.dispatchEvent(new PointerEvent(type, { bubbles: true, cancelable: true, composed: true,
                    pointerId: 77, pointerType: 'pen', isPrimary: true, clientX: x, clientY: y, pressure: 0.5, button: -1, buttons: 32, ...extra }));
                ev('pointerdown', pts[0], { button: 5 });
                for (const p of pts.slice(1)) ev('pointermove', p);
                ev('pointerup', pts[pts.length - 1], { button: 5, buttons: 0, pressure: 0 });
                return true;
            }""",
            [list(p) for p in c],
        )


class Touch:
    def __init__(self, session) -> None:
        self.s = session

    def _send(self, kind: str, points: list[dict]) -> None:
        self.s.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    def tap(self, x: float, y: float, fingers: int = 1, spread: float = 60) -> None:
        pts = [{"x": x + i * spread, "y": y, "id": 10 + i} for i in range(fingers)]
        self._send("touchStart", pts)
        time.sleep(0.05)
        self._send("touchEnd", [])

    def swipe(self, x1: float, y1: float, x2: float, y2: float, steps: int = 8, delay: float = 0.016) -> None:
        self._send("touchStart", [{"x": x1, "y": y1, "id": 7}])
        for i in range(1, steps + 1):
            self._send("touchMove", [{"x": x1 + (x2 - x1) * i / steps, "y": y1 + (y2 - y1) * i / steps, "id": 7}])
            time.sleep(delay)
        self._send("touchEnd", [])

    def pinch(self, cx: float, cy: float, d1: float, d2: float, steps: int = 8) -> None:
        """Two fingers from `d1` apart to `d2` apart around (cx, cy)."""
        def pts(d):
            return [{"x": cx - d / 2, "y": cy, "id": 21}, {"x": cx + d / 2, "y": cy, "id": 22}]

        self._send("touchStart", pts(d1))
        for i in range(1, steps + 1):
            self._send("touchMove", pts(d1 + (d2 - d1) * i / steps))
            time.sleep(0.016)
        self._send("touchEnd", [])
