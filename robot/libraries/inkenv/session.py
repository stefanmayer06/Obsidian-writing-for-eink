"""The connection to Obsidian (Playwright over CDP), shared by all keyword libraries and the `env` command.

`start()` brings up a fresh environment and gets Obsidian to the point a test begins from: the window at
the profile's size, its layout (desktop or tablet), plugins on, Ink Notebook loaded with the test settings,
the sidebars closed. `attach()` connects to an environment that is already running (`robot/bin/env up`).
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from playwright.sync_api import Page, sync_playwright

from . import paths
from .environment import Environment, EnvError
from .profiles import Profile


_FUNCTION = re.compile(r"^(async\s+)?(function\b|\([^()]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>)")


def is_function(code: str) -> bool:
    return bool(_FUNCTION.match(code.strip()))


#: runs a snippet in the page: an expression (`1 + 1`, an IIFE), else statements that `return` a value
_RUN_SNIPPET = """async (code) => {
    let f;
    try { f = new Function(`return (async () => (${code}\n))()`); }
    catch { f = new Function(`return (async () => { ${code}\n })()`); }
    return await f();
}"""


class Session:
    """One environment and one connection to its Obsidian window."""

    def __init__(self) -> None:
        self.env = Environment()
        self._pw = None
        self.browser = None
        self.page: Page | None = None
        self._cdp = None
        self._errors_seen = 0

    # ------------------------------------------------------------------ connection
    def connect(self) -> Page:
        if self.page and not self.page.is_closed():
            return self.page
        if not self.env.running:
            raise EnvError("no environment is running (robot/bin/env up, or a suite's Start Environment)")
        if self._pw is None:
            self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.connect_over_cdp(f"http://127.0.0.1:{self.env.state.cdp_port}")
        pages = [p for c in self.browser.contexts for p in c.pages]
        page = next((p for p in pages if "index.html" in p.url), None)
        if page is None:
            raise EnvError(f"Obsidian's window was not found among {[p.url for p in pages]}")
        self.page = page
        self._cdp = None
        return page

    @property
    def cdp(self):
        if self._cdp is None:
            page = self.connect()
            self._cdp = page.context.new_cdp_session(page)
        return self._cdp

    def disconnect(self) -> None:
        try:
            if self.browser:
                self.browser.close()
        except Exception:
            pass
        try:
            if self._pw:
                self._pw.stop()
        except Exception:
            pass
        self._pw = self.browser = self.page = self._cdp = None

    # ------------------------------------------------------------------ JavaScript in Obsidian
    def eval(self, code: str, arg: Any = None) -> Any:
        """Run JavaScript in Obsidian's window: a snippet, or a function called with `arg`."""
        page = self.connect()
        try:
            if arg is not None or is_function(code):
                return page.evaluate(code.strip(), arg)
            return page.evaluate(_RUN_SNIPPET, code)
        except Exception:
            self.env.check_alive()  # Obsidian quit: say so (with its log) rather than a closed-target error
            raise

    def wait_for(self, code: str, timeout: float = 15, arg: Any = None, what: str | None = None) -> Any:
        """Wait until a JavaScript expression is truthy; returns its value."""
        t0 = time.time()
        last: Any = None
        while time.time() - t0 < timeout:
            try:
                last = self.eval(code, arg)
                if last:
                    return last
            except Exception as e:  # noqa: BLE001 – still loading, keep waiting
                last = e
            time.sleep(0.1)
        raise AssertionError(f"timed out after {timeout:g}s waiting for {what or code!r} (last: {last!r})")

    # ------------------------------------------------------------------ lifecycle
    def start(self, profile: str = "desktop", build: bool = True) -> dict:
        self.disconnect()
        self.env.start(profile, build=build)
        return self.prepare()

    def attach(self, profile: str | None = None) -> dict:
        """Use the running environment (a live one): check its profile, bring Obsidian back to a clean start."""
        if not self.env.running:
            raise EnvError("--reuse: no environment is running (robot/bin/env up --profile …)")
        if profile and self.env.state.profile != profile:
            raise EnvError(f"the running environment plays {self.env.state.profile!r}, this suite needs {profile!r}")
        self.connect()
        self.eval("app.workspace.detachLeavesOfType('ink-notebook'); app.workspace.getLeaf(false).setViewState({ type: 'empty' }); return true")
        self.close_modals()
        return self.summary()

    def stop(self) -> None:
        self.disconnect()
        self.env.stop()

    def prepare(self) -> dict:
        prof: Profile = self.env.profile
        page = self.connect()
        self.wait_for("app.workspace && app.workspace.layoutReady", 60, what="Obsidian's workspace")
        self.set_window(prof.width, prof.height)
        if prof.mobile and not self.eval("app.isMobile"):
            # Obsidian's tablet layout: it reloads its window
            self.eval("window.__beforeReload = true; setTimeout(() => app.emulateMobile(true), 50); return true")
            self.wait_for("!window.__beforeReload && app.workspace && app.workspace.layoutReady && app.isMobile", 60, what="the tablet layout")
            self.set_window(prof.width, prof.height)
        # plugins on (a new vault starts in restricted mode); the test hooks and Ink Notebook load
        self.eval("(async () => { await app.plugins.setEnable(true); return true; })()")
        self.wait_for("!!window.__t && !!app.plugins.plugins['ink-notebook'] && !!app.viewRegistry.viewByType['ink-notebook']", 60, what="Ink Notebook to load")
        self.use_mock_papers()
        self.eval("app.workspace.leftSplit?.collapse?.(); app.workspace.rightSplit?.collapse?.(); return true")
        self.close_modals()
        if prof.bridge:
            # the firmware's pen reader listens from the start: it sees every request the Bridge makes
            from .bridge import Firmware

            Firmware(self).connect()
        self.mark_errors()
        page.bring_to_front()
        return self.summary()

    def use_mock_papers(self) -> None:
        """Point Ink Notebook's arXiv and Hugging Face endpoints at the mock (again after a reload)."""
        self.eval(
            """(base) => {
                const p = app.plugins.plugins['ink-notebook'];
                if (p?.papers?.endpoints) Object.assign(p.papers.endpoints, { arxivApi: `${base}/api/query`, arxivSite: base, popular: `${base}/daily_papers` });
                return true;
            }""",
            f"http://127.0.0.1:{paths.PAPERS_PORT}",
        )

    def summary(self) -> dict:
        s = self.env.state
        info = self.eval(
            "({ obsidianApi: window.__obsidian?.apiVersion ?? null, mobile: app.isMobile,"
            " plugin: app.plugins.plugins['ink-notebook']?.manifest.version, size: [innerWidth, innerHeight], dpr: devicePixelRatio,"
            " android: window.__obsidian?.Platform.isAndroidApp ?? false })"
        )
        return {"profile": s.profile, "vault": s.vault, "build": s.build, "cdp": s.cdp_port, "logs": str(self.env.logs), **info}

    # ------------------------------------------------------------------ helpers every library needs
    def set_window(self, w: int, h: int) -> None:
        self.eval(
            "({ w, h }) => { const win = window.require('@electron/remote').getCurrentWindow(); win.unmaximize(); win.setBounds({ x: 0, y: 0, width: w, height: h }); return true; }",
            {"w": w, "h": h},
        )
        self.wait_for("({ w, h }) => Math.abs(innerWidth - w) <= 1 && Math.abs(innerHeight - h) <= 1", 10, {"w": w, "h": h}, what=f"a {w}×{h} window")

    def close_modals(self) -> None:
        page = self.connect()
        for _ in range(4):
            n = self.eval("document.querySelectorAll('.modal-container').length")
            if not n:
                return
            self.eval("document.querySelectorAll('.modal-container .modal-close-button').forEach((b) => b.click()); return true")
            time.sleep(0.2)
            if self.eval("document.querySelectorAll('.modal-container').length"):
                page.keyboard.press("Escape")
                time.sleep(0.2)

    def errors(self, since_mark: bool = True) -> list[dict]:
        errs = self.eval("window.__testHooks?.errors ?? []") or []
        return errs[self._errors_seen:] if since_mark else errs

    def mark_errors(self) -> None:
        self._errors_seen = len(self.eval("window.__testHooks?.errors ?? []") or [])

    def screenshot(self, path: str) -> str:
        self.connect().screenshot(path=path)
        return path

    def settings(self, patch: dict) -> None:
        self.eval(
            "async (patch) => { const p = __t.plugin(); Object.assign(p.settings, patch); await p.saveSettings(); p.applyInkSettings?.(); return true; }",
            patch,
        )


_session: Session | None = None


def current() -> Session:
    global _session
    if _session is None:
        _session = Session()
    return _session
