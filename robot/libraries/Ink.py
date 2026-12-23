"""Keywords for writing on ink pages: tools, pen strokes, the eraser end and side button, fingers, pages."""

from __future__ import annotations

import time

from robot.api.deco import keyword, library
from robot.utils import timestr_to_secs

from inkenv import input as shapes
from inkenv.input import Pen, Touch
from inkenv.session import current


def _secs(t) -> float:
    return timestr_to_secs(t) if isinstance(t, str) else float(t)


def _points(points) -> list[tuple[float, float]]:
    """`"x,y"` strings, [x, y] pairs, or one list of them."""
    if len(points) == 1 and isinstance(points[0], (list, tuple)) and points[0] and isinstance(points[0][0], (list, tuple)):
        points = points[0]
    out = []
    for p in points:
        if isinstance(p, str):
            x, y = p.replace(" ", "").split(",")
            out.append((float(x), float(y)))
        else:
            out.append((float(p[0]), float(p[1])))
    if not out:
        raise ValueError("no points")
    return out


@library(scope="GLOBAL", auto_keywords=False)
class Ink:
    """Write on the open ink page as a pen and fingers would.

    Points are page coordinates (an A4 page is 1000 × 1414 units) unless a keyword says otherwise,
    written ``x,y``. Shape keywords (`Get Word Points` …) return point lists for any stroke keyword.
    """

    # ------------------------------------------------------------------ pages
    @keyword
    def create_ink_page(self, name: str | None = None) -> str:
        """New ink page (the *New ink page* command); returns the path of its .ink.md file."""
        s = current()
        if name:
            s.settings({"askForPageName": True})
        before = s.eval("app.workspace.getActiveFile()?.path ?? null")
        s.eval("app.commands.executeCommandById('ink-notebook:new-page')")
        if name:
            s.eval(
                """async (name) => {
                    const input = await __t.waitFor(() => document.querySelector('.modal.ink-modal input.ink-wide-input'), 5000, 'name prompt');
                    input.value = name; input.dispatchEvent(new Event('input', { bubbles: true }));
                    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
                    return true;
                }""",
                name,
            )
            s.settings({"askForPageName": False})
        path = s.wait_for(
            """(before) => { const v = app.workspace.getMostRecentLeaf()?.view;
                return v?.getViewType() === 'ink-notebook' && v.surface?.page && v.file && v.file.path !== before ? v.file.path : null; }""",
            15,
            before,
            what="the new ink page",
        )
        time.sleep(0.3)
        return path

    @keyword
    def get_page_info(self) -> dict:
        """The open ink page in numbers: strokes, texts, images, links, figures, shapes, fills, page index …"""
        info = current().eval("__t.pageInfo()")
        if info is None:
            raise AssertionError("no ink page is open")
        return info

    @keyword
    def page_should_have(self, **expected) -> dict:
        """Check numbers of the open page, e.g. ``Page Should Have    strokes=3    texts=1``."""
        info = self.get_page_info()
        wrong = {k: (info.get(k), v) for k, v in expected.items() if str(info.get(k)) != str(v)}
        if wrong:
            raise AssertionError("page differs: " + ", ".join(f"{k} is {a!r}, expected {e!r}" for k, (a, e) in wrong.items()) + f"\n{info}")
        return info

    @keyword
    def wait_until_page_has(self, timeout="5s", **expected) -> dict:
        s = current()
        t0 = time.time()
        info = None
        while time.time() - t0 < _secs(timeout):
            info = s.eval("__t.pageInfo()")
            if info and all(str(info.get(k)) == str(v) for k, v in expected.items()):
                return info
            time.sleep(0.1)
        raise AssertionError(f"the page never had {expected}: {info}")

    @keyword
    def wait_until_ink_file_has(self, path: str, strokes: int | None = None, texts: int | None = None, timeout="6s") -> dict:
        """Wait until the saved .ink.md file has that many strokes / text boxes (counted in its ink data)."""
        return current().wait_for(
            """async ({ p, strokes, texts }) => {
                const f = app.vault.getAbstractFileByPath(p); if (!f) return null;
                const c = await app.vault.read(f);
                const n = { strokes: (c.match(/\\nS /g) ?? []).length, texts: (c.match(/\\nT /g) ?? []).length, data: /%%\\n```ink-data/.test(c) };
                return (strokes === null || n.strokes === strokes) && (texts === null || n.texts === texts) ? n : null;
            }""",
            _secs(timeout),
            {"p": path, "strokes": strokes, "texts": texts},
            what=f"{path} saved with strokes={strokes} texts={texts}",
        )

    @keyword
    def go_to_page(self, number: int) -> None:
        """Turn to page `number` (1 = the first)."""
        s = current()
        s.eval("(i) => { __t.surface().goTo(i); return true; }", int(number) - 1)
        s.wait_for("(i) => __t.surface().pageIndex === i", 5, int(number) - 1, what=f"page {number}")

    @keyword
    def add_page(self, where: str = "end") -> int:
        """Add a page (``after``, ``before`` the current one, or at the ``end``); returns the page count."""
        s = current()
        s.eval("(w) => { __t.surface().addPage(w); return true; }", where)
        return s.eval("__t.surface().document.pages.length")

    @keyword
    def undo(self) -> None:
        current().eval("__t.surface().undo(); return true")

    @keyword
    def redo(self) -> None:
        current().eval("__t.surface().redo(); return true")

    @keyword
    def zoom_page(self, factor: float, x: float = 300, y: float = 400) -> None:
        current().eval("([k, x, y]) => { __t.surface().zoomAt(k, x, y); return true; }", [float(factor), float(x), float(y)])

    @keyword
    def reset_zoom(self) -> None:
        current().eval("__t.surface().resetZoom(); return true")

    # ------------------------------------------------------------------ tools
    @keyword
    def select_tool(self, tool: str, **options) -> None:
        """Pick a tool (``pen``, ``marker``, ``eraser``, ``lasso``, ``shape``, ``text``, ``fill``, ``stamp``),
        with any other tool state, e.g. ``Select Tool    pen    pen=brush    color=#d32f2f``."""
        current().eval("(patch) => { __t.surface().setTools(patch); return true; }", {"tool": tool, **options})

    @keyword
    def set_tools(self, **options) -> None:
        """Change the tool state without changing the tool (``eraser=stroke``, ``shape=arrow`` …)."""
        current().eval("(patch) => { __t.surface().setTools(patch); return true; }", options)

    @keyword
    def get_tool_state(self) -> dict:
        return current().eval("JSON.parse(JSON.stringify(__t.surface().tools))")

    # ------------------------------------------------------------------ the pen
    @keyword
    def draw_stroke(self, *points, side_button: bool = False, android_side_button: bool = False, hold: str | float = 0, pressure: float | None = None, window_coordinates: bool = False) -> None:
        """A pen stroke through the points. ``side_button``: held (desktop: as the right button).
        ``android_side_button``: held only while hovering, as Android reports it. ``hold``: rest at
        the end before lifting (e.g. ``900ms`` to snap a shape)."""
        Pen(current()).stroke(
            _points(points),
            page_coords=not window_coordinates,
            side=side_button,
            android_side=android_side_button,
            hold_ms=_secs(hold) * 1000 if hold else 0,
            pressure=pressure,
        )

    @keyword
    def draw_with_eraser_end(self, *points) -> None:
        """A stroke with the pen's eraser end."""
        Pen(current()).eraser_end(_points(points))

    @keyword
    def pen_tap(self, x: float, y: float, window_coordinates: bool = False) -> None:
        Pen(current()).stroke([(float(x), float(y))], page_coords=not window_coordinates)

    @keyword
    def hover_pen(self, x: float, y: float, side_button: bool = False, window_coordinates: bool = True) -> None:
        """The pen above the screen at a point (window coordinates by default)."""
        pen = Pen(current())
        (cx, cy), = [(float(x), float(y))] if window_coordinates else pen.to_client([(float(x), float(y))])
        pen.hover(cx, cy, buttons=2 if side_button else 0)

    @keyword
    def write_word(self, x: float, y: float, width: float = 120, height: float = 30) -> None:
        """A handwritten-looking word (one connected zigzag) with its top left at (x, y)."""
        Pen(current()).stroke(shapes.word(float(x), float(y), float(width), float(height)))

    @keyword
    def draw_box(self, x: float, y: float, width: float, height: float, hold: str | float = 0) -> None:
        Pen(current()).stroke(shapes.box(float(x), float(y), float(width), float(height)), hold_ms=_secs(hold) * 1000 if hold else 0)

    @keyword
    def draw_line(self, x1: float, y1: float, x2: float, y2: float, hold: str | float = 0, side_button: bool = False) -> None:
        Pen(current()).stroke(shapes.line(float(x1), float(y1), float(x2), float(y2)), hold_ms=_secs(hold) * 1000 if hold else 0, side=side_button)

    @keyword
    def draw_circle(self, cx: float, cy: float, r: float, hold: str | float = 0) -> None:
        Pen(current()).stroke(shapes.circle(float(cx), float(cy), float(r)), hold_ms=_secs(hold) * 1000 if hold else 0)

    @keyword
    def get_word_points(self, x: float, y: float, width: float = 120, height: float = 30) -> list:
        return [list(p) for p in shapes.word(float(x), float(y), float(width), float(height))]

    @keyword
    def get_box_points(self, x: float, y: float, width: float, height: float) -> list:
        return [list(p) for p in shapes.box(float(x), float(y), float(width), float(height))]

    @keyword
    def get_line_points(self, x1: float, y1: float, x2: float, y2: float, step: float = 4) -> list:
        return [list(p) for p in shapes.line(float(x1), float(y1), float(x2), float(y2), float(step))]

    @keyword
    def get_path_points(self, *corners, step: float = 3) -> list:
        """Points every `step` units along a path through the corners (``x,y`` each)."""
        return [list(p) for p in shapes.along(_points(corners), float(step))]

    @keyword
    def get_wave_points(self, x: float, y: float, count: int = 30) -> list:
        return [list(p) for p in shapes.wave(float(x), float(y), int(count))]

    @keyword
    def page_to_window(self, x: float, y: float) -> list:
        """Window (CSS) coordinates of a point of the open page."""
        return list(Pen(current()).to_client([(float(x), float(y))])[0])

    # ------------------------------------------------------------------ fingers
    @keyword
    def touch_tap(self, x: float, y: float, fingers: int = 1) -> None:
        """Fingers tap at a window point (two: undo, three: redo)."""
        Touch(current()).tap(float(x), float(y), int(fingers))

    @keyword
    def touch_swipe(self, x1: float, y1: float, x2: float, y2: float, steps: int = 8) -> None:
        """A finger swipes between two window points."""
        Touch(current()).swipe(float(x1), float(y1), float(x2), float(y2), int(steps))

    @keyword
    def touch_pinch(self, x: float, y: float, start_distance: float, end_distance: float) -> None:
        """Two fingers pinch around a window point (apart: zoom in)."""
        Touch(current()).pinch(float(x), float(y), float(start_distance), float(end_distance))

    # ------------------------------------------------------------------ toolbar
    @keyword
    def click_toolbar(self, selector: str) -> None:
        """Click a button of the open ink page's toolbar (``.ink-tool-pen``, ``.ink-tb-more`` …)."""
        s = current()
        s.eval("document.querySelectorAll('.notice').forEach((n) => n.remove()); return true")
        s.connect().click(f".workspace-leaf.mod-active {selector}", timeout=5000)

    @keyword
    def get_element_center(self, selector: str) -> list:
        """Window coordinates of an element's centre."""
        c = current().eval("(s) => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }", selector)
        if c is None:
            raise AssertionError(f"no element {selector}")
        return c
