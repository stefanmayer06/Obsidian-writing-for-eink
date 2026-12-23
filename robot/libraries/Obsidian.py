"""Keywords for Obsidian itself: JavaScript, commands, files, the vault, the UI, screenshots, errors."""

from __future__ import annotations

import base64
import re
import time
from pathlib import Path

from robot.api import logger
from robot.api.deco import keyword, library
from robot.libraries.BuiltIn import BuiltIn
from robot.utils import timestr_to_secs

from inkenv.session import current

#: harmless noise in Obsidian's console
DEFAULT_IGNORED_ERRORS = [r"ResizeObserver loop", r"net::ERR", r"Failed to load resource"]


def _secs(t) -> float:
    return timestr_to_secs(t) if isinstance(t, str) else float(t)


@library(scope="GLOBAL", auto_keywords=False)
class Obsidian:
    """Drive Obsidian: run JavaScript in its window, run commands, open and check vault files, click
    and type in its UI, take screenshots and check for errors.

    Selectors are CSS (Playwright syntax also works, e.g. ``text=OK``). JavaScript snippets are
    expressions (``app.isMobile``) or statements that ``return`` a value; a function (``(x) => x * 2``)
    is called with the keyword's ``arg``. ``__t`` in the page has helpers: ``__t.plugin()``,
    ``__t.view()``, ``__t.surface()``, ``__t.pageInfo()``, ``__t.read(path)``, ``__t.waitFor(fn)``.
    """

    # ------------------------------------------------------------------ JavaScript
    @keyword
    def evaluate_javascript(self, code: str, arg=None):
        """Run JavaScript in Obsidian's window and return its (JSON) value."""
        return current().eval(code, arg)

    @keyword
    def wait_until_javascript_is_true(self, code: str, timeout="15s", arg=None, message: str | None = None):
        """Wait until the JavaScript is truthy; returns its value."""
        return current().wait_for(code, _secs(timeout), arg, what=message)

    @keyword
    def javascript_should_be_true(self, code: str, message: str | None = None, arg=None) -> None:
        value = current().eval(code, arg)
        if not value:
            raise AssertionError(message or f"{code} is {value!r}")

    # ------------------------------------------------------------------ commands, files, views
    @keyword
    def run_command(self, command_id: str) -> None:
        """Run an Obsidian command by id (``ink-notebook:new-page``); fails if there is no such command."""
        ok = current().eval("(id) => !!app.commands.commands[id] && app.commands.executeCommandById(id) !== false", command_id)
        if not ok:
            raise AssertionError(f"command {command_id!r} does not exist or did not run")

    @keyword
    def command_should_exist(self, command_id: str) -> None:
        if not current().eval("(id) => !!app.commands.commands[id]", command_id):
            raise AssertionError(f"no command {command_id!r}")

    @keyword
    def get_commands(self, prefix: str = "ink-notebook:") -> list:
        return current().eval("(p) => Object.keys(app.commands.commands).filter((id) => id.startsWith(p)).sort()", prefix)

    @keyword
    def open_file(self, path: str, new_tab: bool = False, view_type: str | None = None) -> str:
        """Open a vault file (in this tab, or a new one) and wait for its view."""
        current().eval(
            "async ({ path, newTab }) => { const f = app.vault.getAbstractFileByPath(path); if (!f) throw new Error('no file ' + path);"
            " const leaf = app.workspace.getLeaf(newTab ? 'tab' : false); await leaf.openFile(f); app.workspace.setActiveLeaf(leaf, { focus: true }); return true; }",
            {"path": path, "newTab": bool(new_tab)},
        )
        return self.wait_for_view(view_type or ("ink-notebook" if path.endswith(".ink.md") else None), path)

    @keyword
    def wait_for_view(self, view_type: str | None = None, file: str | None = None, timeout="15s", matching: str | None = None) -> str:
        """Wait until the active view is of `view_type` (``ink-notebook``, ``markdown`` …) showing `file`
        (or a file whose path matches the regular expression `matching`); returns the file's path.
        An ink view counts once its page is ready."""
        s = current()
        path = s.wait_for(
            """({ type, file, matching }) => {
                const v = app.workspace.getMostRecentLeaf()?.view;
                if (!v || (type && v.getViewType() !== type) || (file && v.file?.path !== file)) return null;
                if (matching && !new RegExp(matching).test(v.file?.path ?? '')) return null;
                if (v.getViewType() === 'ink-notebook' && !(v.surface && v.surface.page)) return null;
                return v.file?.path ?? '(no file)';
            }""",
            _secs(timeout),
            {"type": view_type, "file": file, "matching": matching},
            what=f"a {view_type or 'view'} of {file or matching or 'any file'}",
        )
        time.sleep(0.25)
        return path

    @keyword
    def active_file_should_be(self, path: str) -> None:
        actual = current().eval("app.workspace.getActiveFile()?.path ?? null")
        if actual != path:
            raise AssertionError(f"the active file is {actual!r}, not {path!r}")

    @keyword
    def get_active_file(self) -> str | None:
        return current().eval("app.workspace.getActiveFile()?.path ?? null")

    @keyword
    def get_view_type(self) -> str | None:
        return current().eval("app.workspace.getMostRecentLeaf()?.view?.getViewType() ?? null")

    @keyword
    def close_all_tabs(self) -> None:
        current().eval("app.workspace.iterateRootLeaves((l) => l.detach()); return true")
        time.sleep(0.2)

    # ------------------------------------------------------------------ the vault
    @keyword
    def create_vault_file(self, path: str, content: str = "") -> str:
        """Create (or overwrite) a vault file through Obsidian, so it knows of it at once."""
        current().eval(
            "async ({ path, content }) => { const f = app.vault.getAbstractFileByPath(path); if (f) { await app.vault.modify(f, content); return true; }"
            " const dir = path.split('/').slice(0, -1).join('/'); if (dir && !app.vault.getAbstractFileByPath(dir)) await app.vault.createFolder(dir).catch(() => {});"
            " await app.vault.create(path, content); return true; }",
            {"path": path, "content": content},
        )
        return path

    @keyword
    def copy_fixture_to_vault(self, fixture: str, path: str) -> str:
        """Copy a file from robot/fixtures into the vault (binary files too)."""
        from inkenv import paths

        data = (paths.FIXTURES / fixture).read_bytes()
        current().eval(
            "async ({ path, b64 }) => { const bin = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));"
            " const dir = path.split('/').slice(0, -1).join('/'); if (dir && !app.vault.getAbstractFileByPath(dir)) await app.vault.createFolder(dir).catch(() => {});"
            " const f = app.vault.getAbstractFileByPath(path); if (f) await app.vault.modifyBinary(f, bin.buffer); else await app.vault.createBinary(path, bin.buffer); return true; }",
            {"path": path, "b64": base64.b64encode(data).decode()},
        )
        return path

    @keyword
    def read_vault_file(self, path: str) -> str:
        return current().eval("async (p) => { const f = app.vault.getAbstractFileByPath(p); if (!f) throw new Error('no file ' + p); return app.vault.read(f); }", path)

    @keyword
    def vault_file_should_exist(self, path: str, timeout="5s") -> None:
        current().wait_for("(p) => !!app.vault.getAbstractFileByPath(p)", _secs(timeout), path, what=f"vault file {path}")

    @keyword
    def vault_file_should_not_exist(self, path: str) -> None:
        if current().eval("(p) => !!app.vault.getAbstractFileByPath(p)", path):
            raise AssertionError(f"{path} exists")

    @keyword
    def vault_file_should_contain(self, path: str, text: str, timeout="5s") -> str:
        """Wait until the file contains `text` (it may still be saving); returns its content."""
        return current().wait_for(
            "async ({ p, t }) => { const f = app.vault.getAbstractFileByPath(p); if (!f) return null; const c = await app.vault.read(f); return c.includes(t) ? c : null; }",
            _secs(timeout),
            {"p": path, "t": text},
            what=f"{path} to contain {text!r}",
        )

    @keyword
    def vault_file_should_match(self, path: str, pattern: str, timeout="5s") -> str:
        """Wait until the file matches the regular expression (JavaScript syntax); returns its content."""
        return current().wait_for(
            "async ({ p, re }) => { const f = app.vault.getAbstractFileByPath(p); if (!f) return null; const c = await app.vault.read(f); return new RegExp(re, 'm').test(c) ? c : null; }",
            _secs(timeout),
            {"p": path, "re": pattern},
            what=f"{path} to match /{pattern}/",
        )

    @keyword
    def get_vault_files(self, pattern: str = ".*") -> list:
        """Paths of the vault's files matching a regular expression, sorted."""
        return current().eval("(re) => app.vault.getFiles().map((f) => f.path).filter((p) => new RegExp(re).test(p)).sort()", pattern)

    @keyword
    def get_frontmatter(self, path: str) -> dict:
        return current().wait_for(
            "(p) => { const f = app.vault.getAbstractFileByPath(p); return f && app.metadataCache.getFileCache(f)?.frontmatter; }",
            5,
            path,
            what=f"the frontmatter of {path}",
        )

    @keyword
    def delete_vault_file(self, path: str) -> None:
        current().eval("async (p) => { const f = app.vault.getAbstractFileByPath(p); if (f) await app.vault.delete(f, true); return true; }", path)

    # ------------------------------------------------------------------ settings
    @keyword
    def set_plugin_settings(self, **settings) -> None:
        """Change Ink Notebook's settings (saved and applied as the settings tab does), e.g.
        ``Set Plugin Settings    einkMode=on    holdToShape=${False}``."""
        current().settings(settings)

    @keyword
    def get_plugin_setting(self, name: str):
        return current().eval("(k) => __t.plugin().settings[k]", name)

    # ------------------------------------------------------------------ the UI
    @keyword
    def click(self, selector: str, timeout="5s") -> None:
        """Click an element (it must be visible and enabled)."""
        current().connect().click(selector, timeout=_secs(timeout) * 1000)

    @keyword
    def click_in_active_leaf(self, selector: str, timeout="5s") -> None:
        """Click an element of the active tab (``.workspace-leaf.mod-active <selector>``), notices out of the way."""
        s = current()
        s.eval("document.querySelectorAll('.notice').forEach((n) => n.remove()); return true")
        s.connect().click(f".workspace-leaf.mod-active {selector}", timeout=_secs(timeout) * 1000)

    @keyword
    def wait_for_element(self, selector: str, state: str = "visible", timeout="5s") -> None:
        """Wait until an element is ``visible``, ``hidden``, ``attached`` or ``detached``."""
        current().connect().wait_for_selector(selector, state=state, timeout=_secs(timeout) * 1000)

    @keyword
    def element_should_be_visible(self, selector: str, timeout="5s") -> None:
        self.wait_for_element(selector, "visible", timeout)

    @keyword
    def element_should_not_exist(self, selector: str) -> None:
        n = current().eval("(s) => document.querySelectorAll(s).length", selector)
        if n:
            raise AssertionError(f"{n} element(s) match {selector}")

    @keyword
    def get_element_count(self, selector: str) -> int:
        return current().eval("(s) => document.querySelectorAll(s).length", selector)

    @keyword
    def get_text(self, selector: str) -> str:
        return current().connect().inner_text(selector, timeout=5000)

    @keyword
    def get_texts(self, selector: str) -> list:
        return current().eval("(s) => [...document.querySelectorAll(s)].map((e) => e.textContent.trim())", selector)

    @keyword
    def fill_input(self, selector: str, text: str) -> None:
        current().connect().fill(selector, text, timeout=5000)

    @keyword
    def press_keys(self, *keys: str) -> None:
        """Press keys one after the other (Playwright names: ``Enter``, ``Escape``, ``Control+z`` …)."""
        page = current().connect()
        for k in keys:
            page.keyboard.press(k)

    @keyword
    def type_text(self, text: str, delay_ms: int = 0) -> None:
        current().connect().keyboard.type(text, delay=delay_ms)

    @keyword
    def close_modals(self) -> None:
        current().close_modals()

    @keyword
    def modal_should_be_open(self, text: str | None = None, timeout="5s") -> str:
        """Wait for an Obsidian dialog (containing `text`); returns its text."""
        return current().wait_for(
            "(t) => [...document.querySelectorAll('.modal-container')].map((m) => m.innerText).find((x) => !t || x.includes(t)) ?? null",
            _secs(timeout),
            text,
            what=f"a dialog{f' with {text!r}' if text else ''}",
        )

    @keyword
    def notice_should_appear(self, text: str, timeout="5s") -> str:
        return current().wait_for(
            "(t) => [...document.querySelectorAll('.notice')].map((n) => n.innerText).find((x) => x.includes(t)) ?? null",
            _secs(timeout),
            text,
            what=f"a notice with {text!r}",
        )

    @keyword
    def remove_notices(self) -> None:
        current().eval("document.querySelectorAll('.notice').forEach((n) => n.remove()); return true")

    @keyword
    def set_window_size(self, width: int, height: int) -> None:
        current().set_window(int(width), int(height))

    # ------------------------------------------------------------------ screenshots and errors
    @keyword
    def take_screenshot(self, name: str = "screenshot", embed: bool = True) -> str:
        """Save a screenshot in the output directory's `shots` folder (and show it in the log)."""
        out = Path(BuiltIn().get_variable_value("${OUTPUT DIR}")) / "shots"
        out.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^\w.-]+", "_", name)
        f = out / (safe if safe.endswith(".png") else f"{safe}.png")
        current().screenshot(str(f))
        if embed:
            logger.info(f'<img src="shots/{f.name}" style="max-width:500px;border:1px solid #888">', html=True)
        return str(f)

    @keyword
    def console_should_be_clean(self, *ignore: str) -> None:
        """No page errors, unhandled rejections or console.error since the test (or the last reset) began.
        `ignore`: regular expressions of messages that may appear."""
        patterns = [re.compile(p) for p in (*DEFAULT_IGNORED_ERRORS, *ignore)]
        errs = [e for e in current().errors() if not any(p.search(e["text"]) for p in patterns)]
        if errs:
            raise AssertionError("errors in Obsidian's window:\n" + "\n".join(f"[{e['kind']}] {e['text'][:500]}" for e in errs[:10]))

    @keyword
    def reset_console_errors(self) -> None:
        current().mark_errors()

    @keyword
    def get_console_errors(self) -> list:
        return current().errors()
