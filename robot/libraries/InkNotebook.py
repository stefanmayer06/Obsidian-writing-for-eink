"""Keywords for Ink Notebook's features: what a test asks of a feature, and the facts it checks afterwards.

The interactions use real UI where it matters (toolbar, dialogs, pen); the facts are read from the plugin
and the vault, and returned as dictionaries for the suites to check.
"""

from __future__ import annotations

import json
import subprocess
import time

from robot.api.deco import keyword, library

from inkenv import paths
from inkenv.input import Pen, along
from inkenv.session import current


def _s():
    return current()


@library(scope="GLOBAL", auto_keywords=False)
class InkNotebook:
    # ------------------------------------------------------------------ ink pages and their files
    @keyword
    def get_ink_page_facts(self, ink_path: str) -> dict:
        """The new page's text page, frontmatter, pages, size, paper and toolbar."""
        text = ink_path.replace("/Attachments/", "/").removesuffix(".ink.md") + ".md"
        return _s().eval(
            """async ({ drawing, text }) => {
                const d = app.vault.getAbstractFileByPath(drawing);
                const t = app.vault.getAbstractFileByPath(text);
                await __t.waitFor(() => app.metadataCache.getFileCache(d)?.frontmatter, 5000, 'frontmatter').catch(() => null);
                const s = __t.surface();
                return {
                    textPath: text,
                    text: t ? await app.vault.read(t) : null,
                    fm: app.metadataCache.getFileCache(d)?.frontmatter ?? null,
                    pages: s.document.pages.length,
                    size: [s.page.w, s.page.h],
                    paper: s.page.bg.kind === 'paper' ? s.page.bg.paper.style : s.page.bg.kind,
                    toolbar: !!document.querySelector('.workspace-leaf.mod-active .ink-toolbar .ink-tool-pen'),
                    pageLabel: document.querySelector('.workspace-leaf.mod-active .ink-tb-pagelabel')?.textContent ?? null,
                };
            }""",
            {"drawing": ink_path, "text": text},
        )

    @keyword
    def get_suggested_page_name(self) -> str:
        """Run *New ink page* with the name prompt on; return the name it suggests and cancel."""
        s = _s()
        s.settings({"askForPageName": True})
        s.eval("app.commands.executeCommandById('ink-notebook:new-page')")
        name = s.wait_for("document.querySelector('.modal.ink-modal input.ink-wide-input')?.value", 5, what="the name prompt")
        s.close_modals()
        s.settings({"askForPageName": False})
        return name

    @keyword
    def get_ink_page_of(self, text_path: str) -> str | None:
        """The ink page Ink Notebook pairs with a text page (or None)."""
        return _s().eval("(p) => { const f = app.vault.getAbstractFileByPath(p); return (f && __t.plugin().pairs.drawingFor(f)?.path) ?? null; }", text_path)

    @keyword
    def get_link_target(self, link: str, source: str) -> str | None:
        """Where ``[[link]]`` in `source` leads (Obsidian's link resolution)."""
        return _s().eval("({ l, s }) => app.metadataCache.getFirstLinkpathDest(l, s)?.path ?? null", {"l": link, "s": source})

    @keyword
    def count_strokes_in_file(self, path: str) -> int:
        """Strokes saved in an .ink.md file (its ``S`` lines)."""
        return _s().eval("async (p) => (await __t.read(p)).split('\\n').filter((l) => l.startsWith('S ')).length", path)

    @keyword
    def use_daily_notes(self, folder: str = "Journal", date_format: str = "YYYY-MM-DD") -> str:
        """Turn on Obsidian's Daily notes in `folder`; returns the path today's note will have."""
        return _s().eval(
            """async ({ folder, format }) => {
                const dn = app.internalPlugins.plugins['daily-notes'];
                if (!dn.enabled) await dn.enable();
                dn.instance.options = { folder, format };
                if (!app.vault.getAbstractFileByPath(folder)) await app.vault.createFolder(folder);
                return `${folder}/${window.moment().format(format)}.md`;
            }""",
            {"folder": folder, "format": date_format},
        )

    @keyword
    def stop_using_daily_notes(self) -> None:
        _s().eval("async () => { const dn = app.internalPlugins.plugins['daily-notes']; if (dn.enabled) await dn.disable(); return true; }")

    @keyword
    def wait_for_ink_page_in(self, folder: str, timeout: float = 10) -> str:
        """Wait until a tab shows a (loaded) ink page from `folder`; returns its path."""
        return _s().wait_for(
            "(dir) => app.workspace.getLeavesOfType('ink-notebook').map((l) => l.view).find((v) => v.file?.path.startsWith(dir) && v.inkFile)?.file.path",
            float(timeout),
            folder,
            what=f"an ink page in {folder}",
        )

    @keyword
    def get_stroke_facts(self) -> dict:
        """Shapes among the strokes of the open page (closed polygons, arrows) and its text boxes."""
        return _s().eval(
            """(() => { const p = __t.surface().page;
                return { strokes: p.strokes.length,
                    poly: p.strokes.filter((s) => s.poly).map((s) => ({ closed: !!s.closed, arrow: !!s.arrow, n: s.pts.length / 3 })),
                    texts: p.texts.map((t) => t.text) }; })()"""
        )

    @keyword
    def type_text_box(self, x: float, y: float, text: str) -> None:
        """The text tool: tap at (x, y) on the page and type."""
        s = _s()
        s.eval("(patch) => { __t.surface().setTools(patch); return true; }", {"tool": "text"})
        Pen(s).stroke([(float(x), float(y)), (float(x), float(y))])
        time.sleep(0.25)
        page = s.connect()
        page.keyboard.type(text)
        page.keyboard.press("Escape")
        s.eval("(patch) => { __t.surface().setTools(patch); return true; }", {"tool": "pen"})

    @keyword
    def write_sample_page(self) -> None:
        """The page every transcription test starts from: a paragraph on two lines, a two-item list, a
        handwritten link, a box snapped by holding the pen with a label and an arrow, a typed text box."""
        from inkenv.input import box, word

        s = _s()
        pen = Pen(s)
        s.eval("(patch) => { __t.surface().setTools(patch); return true; }", {"tool": "pen"})
        for x, w in ((100, 110), (225, 120), (360, 130)):
            pen.stroke(word(x, 150, w, 30))
        for x, w in ((100, 70), (185, 140)):
            pen.stroke(word(x, 195, w, 30))
        for y in (320, 365):
            pen.stroke(along([(100, y + 18), (116, y + 19)], 3))
            pen.stroke(word(130, y, 90, 30))
        pen.stroke(word(100, 440, 70, 30))
        pen.stroke(word(185, 440, 150, 30))
        pen.stroke(box(550, 500, 250, 150), hold_ms=900)
        pen.stroke(word(610, 555, 120, 36))
        s.eval("(patch) => { __t.surface().setTools(patch); return true; }", {"tool": "shape", "shape": "arrow"})
        pen.stroke(along([(800, 575), (950, 575)], 8))
        self.type_text_box(100, 780, "See [[Welcome]] for details")

    @keyword
    def get_selection_size(self) -> int:
        return _s().eval("__t.surface().selection.strokes.size")

    # ------------------------------------------------------------------ the text page
    @keyword
    def get_ink_header(self, ink_path: str) -> dict:
        """The ink page's header line (H …): diagram areas (regions) and handwritten links."""
        return _s().eval(
            "async (p) => JSON.parse((await __t.read(p)).split('\\n').find((l) => l.startsWith('H ')).slice(2))",
            ink_path,
        )

    @keyword
    def get_figure_pixels(self, timeout: float = 8) -> dict:
        """The live figure on the text page: its canvas size and how many dark pixels it has."""
        return _s().eval(
            """async (timeout) => {
                await __t.waitFor(() => document.querySelector('.workspace-leaf.mod-active .ink-figure canvas'), timeout, 'figure');
                await __t.sleep(300);
                const c = document.querySelector('.workspace-leaf.mod-active .ink-figure canvas');
                const data = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
                let dark = 0;
                for (let i = 0; i < data.length; i += 4) if (data[i] < 100) dark++;
                return { w: c.width, h: c.height, dark };
            }""",
            float(timeout) * 1000,
        )

    @keyword
    def get_hand_link_count(self) -> int:
        return _s().eval("Object.keys(__t.surface().meta.handLinks).length")

    @keyword
    def append_to_vault_file(self, path: str, text: str) -> None:
        _s().eval("async ({ p, t }) => { await app.vault.process(app.vault.getAbstractFileByPath(p), (md) => md + t); return true; }", {"p": path, "t": text})

    @keyword
    def show_notes_panel(self) -> str:
        """The ink page's notes panel (typed notes of the text page); returns what it shows."""
        s = _s()
        s.eval("__t.view().toggleNotes(); return true")
        return s.wait_for(
            "document.querySelector('.workspace-leaf.mod-active .ink-notes-panel .markdown-rendered') && document.querySelector('.workspace-leaf.mod-active .ink-notes-panel .ink-notes-body').textContent",
            5,
            what="the notes panel",
        )

    # ------------------------------------------------------------------ pages and paper
    @keyword
    def get_page_numbers(self) -> dict:
        return _s().eval(
            "({ count: __t.surface().pageCount, index: __t.surface().pageIndex, label: document.querySelector('.workspace-leaf.mod-active .ink-tb-pagelabel')?.textContent ?? null })"
        )

    @keyword
    def change_paper(self, style: str, color: str | None = None) -> dict:
        """The page's *Paper* dialog: pick a style (and colour) and confirm; returns the page's paper."""
        s = _s()
        s.eval("void __t.view().changePaper(); return true")
        page = s.connect()
        page.wait_for_selector(".modal.ink-paper-picker", timeout=5000)
        page.click(f'.modal.ink-paper-picker .ink-paper-card[data-style="{style}"]')
        if color:
            page.click(f'.modal.ink-paper-picker .ink-segmented button[data-value="{color}"]')
        page.click(".modal.ink-paper-picker button.mod-cta")
        return s.eval("({ ...__t.surface().page.bg.paper, strokes: __t.surface().page.strokes.length })")

    @keyword
    def swipe_page(self, direction: str = "left") -> int:
        """A finger swipes across the lower part of the page (left: next page); returns the page index."""
        from inkenv.input import Touch

        s = _s()
        (sx, sy), = Pen(s).to_client([(500, 1200)])
        time.sleep(0.8)
        dx = -240 if direction == "left" else 240
        Touch(s).swipe(sx, sy, sx + dx, sy)
        time.sleep(0.4)
        return s.eval("__t.surface().pageIndex")

    # ------------------------------------------------------------------ performance
    @keyword
    def fill_page_with_strokes(self, count: int = 300) -> int:
        """Put `count` more handwritten-looking strokes on the open page (in one change); returns the total."""
        return _s().eval(
            """(n) => {
                const s = __t.surface(); const p = s.page; const strokes = [];
                for (let i = 0; i < n; i++) {
                    const pts = new Float32Array(40 * 3);
                    for (let k = 0; k < 40; k++) { pts[k * 3] = 60 + (i % 15) * 60 + k * 1.2; pts[k * 3 + 1] = 900 + Math.floor(i / 15) * 22 + (k % 2) * 12; pts[k * 3 + 2] = 0.5; }
                    strokes.push({ id: `perf${i}`, pen: 'fountain', color: '#000000', width: 1.8, pts });
                }
                s.commitPage({ ...p, strokes: [...p.strokes, ...strokes] }, 'all');
                return s.page.strokes.length;
            }""",
            int(count),
        )

    @keyword
    def start_measuring_pen_moves(self) -> None:
        """Time Ink Notebook's pen move handler from now on."""
        _s().eval(
            """(() => { const input = __t.surface().input; if (window.__restoreMove) window.__restoreMove();
                const orig = input.onMove.bind(input); window.__moves = [];
                input.onMove = (e, raw) => { const t0 = performance.now(); orig(e, raw); window.__moves.push(performance.now() - t0); };
                window.__restoreMove = () => { input.onMove = orig; window.__restoreMove = null; }; return true; })()"""
        )

    @keyword
    def stop_measuring_pen_moves(self) -> dict:
        """The pen move handler's times (ms) since `Start Measuring Pen Moves`: n, median, p95, max."""
        return _s().eval(
            """(() => { window.__restoreMove?.(); const a = (window.__moves || []).slice().sort((x, y) => x - y);
                return { n: a.length, median: a[Math.floor(a.length / 2)], p95: a[Math.floor(a.length * 0.95)], max: a[a.length - 1] }; })()"""
        )

    @keyword
    def measure_turning_to_previous_page(self) -> float:
        """Add a page at the end, then time turning back to the (full) page before it (ms)."""
        return _s().eval(
            "async () => { const s = __t.surface(); s.addPage('end'); await __t.sleep(600); const t0 = performance.now(); s.prev(); return performance.now() - t0; }"
        )

    # ------------------------------------------------------------------ files: reload, Markdown, embeds, conversion
    @keyword
    def get_restored_ink_page(self, ink_path: str) -> dict:
        """After a reload: the tab of `ink_path` (tabs come back deferred, loaded when shown); shows it and
        returns whether its ink page is back and how many strokes it has on all pages."""
        return _s().eval(
            """async (d) => {
                const leaf = await __t.waitFor(() => app.workspace.getLeavesOfType('ink-notebook').find((l) => l.getViewState().state?.file === d), 8000, 'leaf back').catch(() => null);
                if (!leaf) return { back: false, strokes: 0 };
                await leaf.loadIfDeferred?.();
                app.workspace.setActiveLeaf(leaf, { focus: true });
                await __t.waitFor(() => leaf.view.inkFile && leaf.view.surface?.page, 8000, 'view loaded').catch(() => null);
                return { back: !!leaf.view.inkFile, strokes: leaf.view.surface?.document.pages.reduce((a, p) => a + p.strokes.length, 0) ?? 0 };
            }""",
            ink_path,
        )

    @keyword
    def open_as_markdown(self) -> None:
        """The ink page's *Open as Markdown*: its file in Obsidian's editor."""
        _s().eval("async () => { await __t.plugin().openAsMarkdown(app.workspace.getMostRecentLeaf()); return true; }")

    @keyword
    def open_in_view(self, path: str, view_type: str, mode: str | None = None) -> None:
        """Ask Obsidian for a file in a given view type (in a new tab), as a link or another plugin may."""
        _s().eval(
            """async ({ path, type, mode }) => {
                const leaf = app.workspace.getLeaf('tab');
                await leaf.setViewState({ type, state: mode ? { file: path, mode } : { file: path }, active: true });
                app.workspace.setActiveLeaf(leaf, { focus: true });
                return true;
            }""",
            {"path": path, "type": view_type, "mode": mode},
        )

    @keyword
    def count_embedded_page_canvases(self, timeout: float = 8) -> int:
        """Pages an embedded ink page shows in the active note (reading view)."""
        s = _s()
        s.wait_for("document.querySelector('.workspace-leaf.mod-active .ink-preview canvas')", float(timeout), what="an embedded ink page")
        time.sleep(0.3)
        return s.eval("document.querySelectorAll('.workspace-leaf.mod-active .ink-preview canvas').length")

    @keyword
    def create_excalidraw_ink_page(self, drawing: str, text: str, elements_fixture: str) -> None:
        """An ink page as earlier versions made it with Excalidraw (compressed JSON), and its text page
        with an embedded diagram area."""
        elements = json.loads((paths.FIXTURES / elements_fixture).read_text())
        data = json.dumps({"type": "excalidraw", "version": 2, "elements": elements, "appState": {}, "files": {}})
        packed = self.lz_compress_to_base64(data)
        packed = "\n\n".join(packed[i : i + 256] for i in range(0, len(packed), 256))
        stem = drawing.removesuffix(".md")
        text_link = text.removesuffix(".md")
        region = next(e["id"] for e in elements if e.get("customData", {}).get("inkNotebook", {}).get("role") == "region")
        files = {
            drawing: f'---\nexcalidraw-plugin: parsed\nink-text: "[[{text_link}]]"\n---\n# Excalidraw Data\n\n%%\n## Drawing\n```compressed-json\n{packed}\n```\n%%',
            text: f'---\nink-drawing: "[[{stem}]]"\n---\n%% ink-notebook:start %%\n![[{stem}#^area={region}|300]]\n%% ink-notebook:end v1 %%\n',
        }
        for path, content in files.items():
            _s().eval(
                "async ({ path, content }) => { const dir = path.split('/').slice(0, -1).join('/');"
                " if (dir && !app.vault.getAbstractFileByPath(dir)) await app.vault.createFolder(dir).catch(() => {});"
                " await app.vault.create(path, content); return true; }",
                {"path": path, "content": content},
            )

    @keyword
    def parse_ink_file(self, path: str) -> dict:
        """An .ink.md file as Ink Notebook reads it: its pages (paper, strokes, texts) and diagram areas."""
        return _s().eval(
            """async (p) => { const ink = __t.plugin().internals.parseInkFile(await __t.read(p));
                return { pages: ink.doc.pages.map((pg) => ({ bg: pg.bg, paper: pg.bg.paper?.style ?? pg.bg.kind, strokes: pg.strokes.length, texts: pg.texts.map((t) => t.text) })),
                         regions: ink.meta.regions.map((r) => r.id) }; }""",
            path,
        )

    # ------------------------------------------------------------------ PDF
    @keyword
    def create_test_pdf(self, path: str, pages: int = 3, title: str = "Lecture slide", rotate_page: int = 0, width: int = 595, height: int = 842) -> str:
        """A PDF in the vault (made with pdf-lib): `pages` pages titled "<title> n"; page `rotate_page`
        (1 = the first) turned by 90°."""
        js = """
const { PDFDocument, StandardFonts, degrees } = require(process.argv[1]);
(async () => {
  const [n, title, rot, w, h] = [Number(process.argv[2]), process.argv[3], Number(process.argv[4]), Number(process.argv[5]), Number(process.argv[6])];
  const doc = await PDFDocument.create();
  const font = await doc.embedFont(StandardFonts.Helvetica);
  for (let i = 1; i <= n; i++) {
    const p = doc.addPage([w, h]);
    p.drawText(`${title} ${i}`, { x: 60, y: h - 82, size: 28, font });
    if (i === rot) p.setRotation(degrees(90));
  }
  process.stdout.write(Buffer.from(await doc.save()).toString('base64'));
})();
"""
        b64 = subprocess.run(
            ["node", "-e", js, str(paths.REPO / "node_modules/pdf-lib"), str(pages), title, str(rotate_page), str(width), str(height)],
            capture_output=True, text=True, check=True,
        ).stdout
        _s().eval(
            "async ({ path, b64 }) => { const bin = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));"
            " const dir = path.split('/').slice(0, -1).join('/'); if (dir && !app.vault.getAbstractFileByPath(dir)) await app.vault.createFolder(dir).catch(() => {});"
            " await app.vault.createBinary(path, bin.buffer); return true; }",
            {"path": path, "b64": b64},
        )
        return path

    @keyword
    def create_test_image(self, path: str, width: int = 800, height: int = 600) -> str:
        """A PNG in the vault (a light grey picture with a dark frame and a diagonal)."""
        import base64
        import io

        from PIL import Image, ImageDraw

        img = Image.new("RGB", (int(width), int(height)), (235, 235, 235))
        d = ImageDraw.Draw(img)
        d.rectangle([10, 10, int(width) - 10, int(height) - 10], outline=(40, 40, 40), width=6)
        d.line([10, 10, int(width) - 10, int(height) - 10], fill=(40, 40, 40), width=6)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        _s().eval(
            "async ({ path, b64 }) => { const bin = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));"
            " const dir = path.split('/').slice(0, -1).join('/'); if (dir && !app.vault.getAbstractFileByPath(dir)) await app.vault.createFolder(dir).catch(() => {});"
            " await app.vault.createBinary(path, bin.buffer); return true; }",
            {"path": path, "b64": base64.b64encode(buf.getvalue()).decode()},
        )
        return path

    @keyword
    def get_pdf_pages_of_ink_page(self, pdf: str | None = None) -> list:
        """The open ink page's pages: background (kind, PDF page) and size; waits for the PDF to render."""
        return _s().eval(
            """async (pdf) => {
                if (pdf) await __t.waitFor(() => __t.plugin().images.pdfPage(pdf, 1, 100), 8000, 'pdf page').catch(() => null);
                return __t.surface().document.pages.map((p) => ({ kind: p.bg.kind, page: p.bg.page ?? null, path: p.bg.path ?? null, w: p.w, h: p.h }));
            }""",
            pdf,
        )

    @keyword
    def get_pdf_file_facts(self, path: str) -> dict:
        """A PDF of the vault, read with pypdf: pages, each page's rotation, the file size, its text."""
        from pypdf import PdfReader

        from inkenv.session import current

        file = current().env.vault / path
        reader = PdfReader(str(file))
        return {
            "pages": len(reader.pages),
            "rotations": [p.rotation for p in reader.pages],
            "bytes": file.stat().st_size,
            "text": [p.extract_text() or "" for p in reader.pages],
        }

    # ------------------------------------------------------------------ papers from arXiv
    @keyword
    def wait_for_paper_cards(self, count: int, timeout: float = 15) -> dict:
        """Wait until the paper search lists `count` papers and is done loading; returns `Get Paper List`."""
        _s().wait_for(
            "(n) => document.querySelectorAll('.ink-arxiv-card').length === n && !document.querySelector('.ink-arxiv-status span')",
            float(timeout),
            int(count),
            what=f"{count} papers listed",
        )
        return self.get_paper_list()

    @keyword
    def get_paper_list(self) -> dict:
        """What the paper search shows: heading, line below it, the cards, whether *Load more* is there."""
        return _s().eval(
            """(() => ({
                heading: document.querySelector('.ink-arxiv-title')?.textContent ?? null,
                sub: document.querySelector('.ink-arxiv-sub')?.textContent ?? null,
                cards: [...document.querySelectorAll('.ink-arxiv-card')].map((c) => ({
                    title: c.querySelector('.ink-arxiv-card-title')?.textContent ?? null,
                    meta: c.querySelector('.ink-arxiv-card-meta')?.textContent ?? null,
                    button: c.querySelector('.ink-arxiv-import')?.textContent ?? null,
                    abstract: !!c.querySelector('.ink-arxiv-card-abstract'),
                })),
                more: !!document.querySelector('.ink-arxiv-more:not([hidden])'),
            }))()"""
        )

    @keyword
    def search_papers(self, query: str, expected: int) -> dict:
        """Type a search (words, an arXiv id or link) and wait for `expected` results."""
        page = _s().connect()
        page.fill(".ink-arxiv-input", query, timeout=5000)
        page.keyboard.press("Enter")
        return self.wait_for_paper_cards(expected)

    @keyword
    def open_paper_search_for_this_ink_page(self) -> None:
        """The ink page's *Insert → Pages of a paper from arXiv*: found papers are added to it."""
        _s().eval("__t.plugin().openPaperSearch(__t.view()); return true")

    @keyword
    def wait_until_ink_page_has_pages(self, count: int, timeout: float = 15) -> dict:
        """Wait for the open ink page to have `count` pages; returns its page index and pages."""
        return _s().wait_for(
            "(n) => { const s = __t.surface(); return s.document.pages.length === n && { pages: n, at: s.pageIndex, bgs: s.document.pages.map((p) => p.bg) }; }",
            float(timeout),
            int(count),
            what=f"{count} pages",
        )

    # ------------------------------------------------------------------ shapes, flowcharts, libraries, Mermaid
    @keyword
    def get_page_objects(self) -> dict:
        """The open page's strokes and text boxes as facts: for strokes id, closed, arrow, attached
        ends (from/to), fill, fill style, point count, whether every segment is horizontal or vertical
        (``square``), vertical extent; for texts the text, its container and alignment."""
        return _s().eval(
            """(() => { const p = __t.surface().page;
                const strokes = p.strokes.map((s) => {
                    const n = s.pts.length / 3; const pts = Array.from({ length: n }, (_, i) => [s.pts[i * 3], s.pts[i * 3 + 1]]);
                    return { id: s.id, closed: !!s.closed, arrow: !!s.arrow, from: s.from ?? null, to: s.to ?? null, fill: s.fill ?? null,
                        fillStyle: s.fillStyle ?? null, n, square: pts.every((q, i) => i === 0 || q[0] === pts[i - 1][0] || q[1] === pts[i - 1][1]),
                        minY: Math.min(...pts.map((q) => q[1])), maxY: Math.max(...pts.map((q) => q[1])) };
                });
                return { strokes, texts: p.texts.map((t) => ({ text: t.text, container: t.container ?? null, align: t.align ?? null })), w: p.w, h: p.h }; })()"""
        )

    @keyword
    def count_matches_in_vault_file(self, path: str, pattern: str) -> int:
        """How often a regular expression (JavaScript syntax) matches in a vault file."""
        return _s().eval("async ({ p, re }) => ((await __t.read(p)).match(new RegExp(re, 'g')) ?? []).length", {"p": path, "re": pattern})

    @keyword
    def get_library_sources(self) -> list:
        """The libraries the object library panel offers (Flowchart, My library, Mermaid, vault libraries)."""
        return _s().eval("[...document.querySelectorAll('.workspace-leaf.mod-active .ink-library-source')].map((b) => b.getAttribute('aria-label'))")

    @keyword
    def unfold_library_panel(self) -> None:
        """The panel folds while you place things on the page; open it again."""
        _s().eval(
            "() => { const p = document.querySelector('.workspace-leaf.mod-active .ink-library-panel'); if (p?.classList.contains('is-folded')) p.querySelector('.ink-library-fold').click(); return true; }"
        )

    @keyword
    def put_cursor_before(self, text: str) -> None:
        """In the open Markdown editor: the cursor goes just before the first `text`."""
        _s().eval(
            "(t) => { const ed = app.workspace.activeEditor.editor; const i = ed.getValue().indexOf(t); if (i < 0) throw new Error('not in the note: ' + t); ed.setCursor(ed.offsetToPos(i)); return true; }",
            text,
        )

    @keyword
    def get_mermaid_dialog(self, timeout: float = 5) -> dict:
        """The Mermaid dialog once it has drawn its preview: code, name, what it holds, preview width."""
        s = _s()
        s.wait_for("/shapes/.test(document.querySelector('.ink-mermaid-status')?.textContent ?? '')", float(timeout), what="the Mermaid preview")
        return s.eval(
            """(() => ({ code: document.querySelector('.ink-mermaid-code').value, name: document.querySelector('.ink-mermaid-name input').value,
                status: document.querySelector('.ink-mermaid-status').textContent, preview: document.querySelector('.ink-mermaid-canvas').width }))()"""
        )

    @keyword
    def set_mermaid_code(self, code: str) -> None:
        _s().eval(
            "(code) => { const ta = document.querySelector('.ink-mermaid-code'); ta.value = code; ta.dispatchEvent(new Event('input', { bubbles: true })); return true; }",
            code,
        )

    @keyword
    def get_my_library(self, path: str = "Ink libraries/My library.excalidrawlib", timeout: float = 5) -> list:
        """The items of an Excalidraw library file: name, element types, first element's fill."""
        return _s().wait_for(
            """async (p) => { const f = app.vault.getAbstractFileByPath(p); if (!f) return null;
                const items = JSON.parse(await app.vault.read(f)).libraryItems;
                return items.length && items.map((i) => ({ name: i.name, types: i.elements.map((e) => e.type), fill: i.elements[0]?.backgroundColor ?? null })); }""",
            float(timeout),
            path,
            what=f"items in {path}",
        )

    # ------------------------------------------------------------------ settings tab
    @keyword
    def open_ink_notebook_settings(self) -> None:
        """Obsidian's settings, on Ink Notebook's tab."""
        s = _s()
        s.eval("app.setting.open(); app.setting.openTabById('ink-notebook'); return true")
        s.wait_for("document.querySelectorAll('.mod-settings .setting-item-name').length > 5", 5, what="Ink Notebook's settings")
        time.sleep(0.2)

    @keyword
    def get_setting_names(self) -> list:
        """The names of the settings shown in the open settings tab."""
        return _s().eval("[...document.querySelectorAll('.mod-settings .vertical-tab-content .setting-item-name')].map((e) => e.textContent.trim())")

    @staticmethod
    def _setting(name: str) -> str:
        return f'.mod-settings .setting-item:has(> .setting-item-info .setting-item-name:text-is("{name}"))'

    @keyword
    def choose_in_setting(self, name: str, value: str) -> None:
        """Pick a value (its option value) in the dropdown of the named setting."""
        _s().connect().select_option(f"{self._setting(name)} select", value, timeout=5000)

    @keyword
    def click_button_in_setting(self, name: str, button: str) -> None:
        _s().connect().click(f'{self._setting(name)} button:text-is("{button}")', timeout=5000)

    @keyword
    def get_saved_plugin_data(self) -> dict:
        """Ink Notebook's data.json as saved in the vault."""
        return _s().eval("async () => JSON.parse(await app.vault.adapter.read(`${app.vault.configDir}/plugins/ink-notebook/data.json`))")

    # ------------------------------------------------------------------ recognition
    @keyword
    def get_transcription_queue(self) -> list:
        """Ink pages waiting to be transcribed (the offline queue)."""
        return _s().eval("[...(__t.plugin().settings.queue ?? [])]")

    # ------------------------------------------------------------------ helpers for fixtures
    @keyword
    def lz_compress_to_base64(self, text: str) -> str:
        """LZ-String's compressToBase64 (the format of Excalidraw's compressed drawings)."""
        js = "const L = require(process.argv[1]); process.stdout.write(L.compressToBase64(require('fs').readFileSync(0, 'utf8')));"
        return subprocess.run(
            ["node", "-e", js, str(paths.REPO / "node_modules/lz-string/libs/lz-string.js")], input=text, capture_output=True, text=True, check=True
        ).stdout

    @keyword
    def to_json(self, value) -> str:
        return json.dumps(value)
