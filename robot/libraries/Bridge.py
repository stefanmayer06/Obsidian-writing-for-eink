"""Keywords for instant ink: the Bridge's host, what the firmware is asked to do, the firmware's pen reader."""

from __future__ import annotations

from robot.api.deco import keyword, library
from robot.utils import timestr_to_secs

from inkenv import input as shapes
from inkenv.bridge import Firmware
from inkenv.input import Pen
from inkenv.session import current


def _secs(t) -> float:
    return timestr_to_secs(t) if isinstance(t, str) else float(t)


@library(scope="GLOBAL", auto_keywords=False)
class Bridge:
    """The ``boox`` profile runs the Bridge's real control code on the JVM (``E2eServer.kt``) with the Boox
    firmware replaced by a report: every request the firmware would get — draw or not, the area, the parts
    left out, the pen, how many strokes it drew or missed, the placement — arrives as a *firmware request*.

    Predicates are JavaScript about the request ``m``, e.g. ``m.armed && m.exclude.length === 0``.
    Fields: ``armed``, ``limit`` [l, t, r, b] px, ``exclude``, ``sent``, ``surface``, ``pen`` {style,
    width, color}, ``clears``, ``ui``, ``uiDone``, ``missed``, ``drawn``, ``fromWindow``, ``source``,
    ``offset``, ``correction``, ``win``, ``app``, ``calibrated``.
    """

    @keyword
    def get_firmware_request(self) -> dict | None:
        """The last request the Bridge made of the firmware."""
        return Firmware(current()).last()

    @keyword
    def wait_for_firmware_request(self, predicate: str = "true", timeout="5s") -> dict:
        """Wait until the last firmware request matches the JavaScript predicate about ``m``; returns it."""
        return Firmware(current()).wait(predicate, _secs(timeout))

    @keyword
    def firmware_should_draw(self, timeout="5s") -> dict:
        return Firmware(current()).wait("m.armed", _secs(timeout))

    @keyword
    def firmware_should_not_draw(self, timeout="5s") -> dict:
        return Firmware(current()).wait("!m.armed", _secs(timeout))

    @keyword
    def get_instant_ink_state(self) -> dict | None:
        """What Ink Notebook says about instant ink on the open page (``armed``, ``reason``, ``strokes``)."""
        return current().eval("__t.plugin().fastInk.onPage")

    @keyword
    def get_page_on_screen(self) -> dict:
        """The page (the paper) on screen in window coordinates: where ink stays, and the firmware's area."""
        return current().eval(
            """(() => { const s = __t.surface(); const r = s.el.getBoundingClientRect();
                const x0 = Math.max(r.left, r.left + s.view.ox), y0 = Math.max(r.top, r.top + s.view.oy);
                const x1 = Math.min(r.right, r.left + s.view.ox + s.page.w * s.view.scale), y1 = Math.min(r.bottom, r.top + s.view.oy + s.page.h * s.view.scale);
                return { x: x0, y: y0, w: x1 - x0, h: y1 - y0, view: { x: r.left, y: r.top, w: r.width, h: r.height } }; })()"""
        )

    @keyword
    def expected_firmware_area(self) -> list:
        """The firmware's area for the page on screen, in screen pixels, as the Bridge should compute it."""
        prof = current().env.profile
        r = self.get_page_on_screen()
        import math

        k, bar = prof.dpr, prof.status_bar * prof.dpr
        return [math.ceil(r["x"]) * k, math.ceil(r["y"]) * k + bar, math.floor(r["x"] + r["w"]) * k, math.floor(r["y"] + r["h"]) * k + bar]

    @keyword
    def firmware_should_leave_out(self, selector: str, timeout="5s") -> dict:
        """Wait until the firmware request leaves out the place of an element over the page (a card, a
        button …): a part left out starting at its top left corner (within the page, 4 px margin, ±2 px)."""
        import math

        s = current()
        prof = s.env.profile
        r = s.eval(
            "(sel) => { const e = document.querySelector(sel); if (!e) return null; const b = e.getBoundingClientRect(); return { x: b.left, y: b.top }; }",
            selector,
        )
        if r is None:
            raise AssertionError(f"no element {selector}")
        page = self.get_page_on_screen()
        k, bar = prof.dpr, prof.status_bar * prof.dpr
        top = math.floor(max(r["y"], math.ceil(page["y"]))) * k + bar - 4
        left = math.floor(max(r["x"], math.ceil(page["x"]))) * k - 4
        return Firmware(s).wait(f"m.armed && m.exclude.some((r) => Math.abs(r[0] - {left}) <= 2 && Math.abs(r[1] - {top}) <= 2)", _secs(timeout))

    @keyword
    def firmware_pen_down(self, x: float, y: float) -> None:
        """The firmware's pen reader reports a pen-down at a window point."""
        Firmware(current()).pen_down(float(x), float(y))

    @keyword
    def write_with_instant_ink(self, *points, firmware_draws: bool = True, hold="0s", window_coordinates: bool = True) -> None:
        """A pen stroke as on a Boox: the firmware's pen reader reports the pen-down first (unless
        ``firmware_draws=False``: a stroke the firmware does not draw), then Obsidian gets the pen events."""
        from Ink import _points

        s = current()
        fw = Firmware(s)
        pts = _points(points)

        def report(c):
            if firmware_draws:
                fw.pen_down(*c)

        Pen(s).stroke(pts, page_coords=not window_coordinates, hold_ms=_secs(hold) * 1000, before_down=report)

    @keyword
    def get_wave_points_at(self, x: float, y: float, count: int = 30) -> list:
        """A wavy stroke starting at a window point (for instant ink tests, which work in window coordinates)."""
        return [list(p) for p in shapes.wave(float(x), float(y), int(count))]

    @keyword
    def press_pen_on(self, selector: str) -> list:
        """The pen comes down on an element (a toolbar button …) and stays down; returns where (window)."""
        s = current()
        c = s.eval(
            "(sel) => { const e = document.querySelector(sel); if (!e) return null; const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }",
            selector,
        )
        if c is None:
            raise AssertionError(f"no element {selector}")
        pen = Pen(s)
        pen.hover(c[0], c[1])
        pen._send("mousePressed", c[0], c[1], clickCount=1, button="left", buttons=1, force=0.5)
        return c

    @keyword
    def lift_pen(self, x: float, y: float) -> None:
        Pen(current())._send("mouseReleased", float(x), float(y), clickCount=1, button="left", buttons=0, force=0)

    @keyword
    def put_element_over_the_page(self, element_id: str, css: str, css_class: str = "", tag: str = "div", text: str = "") -> None:
        """Something of Obsidian's (or another plugin's) over the page: an element with fixed position."""
        current().eval(
            "({ id, css, cls, tag, text }) => { const d = document.createElement(tag); d.id = id; d.className = cls; d.style.cssText = css; d.textContent = text; document.body.appendChild(d); return true; }",
            {"id": element_id, "css": css, "cls": css_class, "tag": tag, "text": text},
        )

    @keyword
    def remove_elements(self, selector: str) -> None:
        current().eval("(sel) => { document.querySelectorAll(sel).forEach((e) => e.remove()); return true; }", selector)

    @keyword
    def stop_instant_ink(self) -> None:
        """Ink Notebook's instant ink goes away (as when the plugin unloads): no more lease renewals."""
        current().eval("__t.plugin().fastInk.destroy(); return true")
