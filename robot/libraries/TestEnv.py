"""Keywords that start, reuse and stop the test environment (Obsidian, Ink Notebook, the mocks, the Bridge)."""

from __future__ import annotations

import base64
import html
import os
import time
from pathlib import Path

from robot.api import logger
from robot.api.deco import keyword, library
from robot.libraries.BuiltIn import BuiltIn

from inkenv import paths
from inkenv.session import current


def _reuse() -> bool:
    v = BuiltIn().get_variable_value("${REUSE}", "False")
    return str(v).lower() in ("true", "1", "yes")


@library(scope="GLOBAL", auto_keywords=False)
class TestEnv:
    """The environment a suite runs in.

    `Start Environment` gives a suite a fresh vault and a freshly started Obsidian playing the profile
    (``desktop``, ``tablet`` or ``boox``). Run with ``--reuse`` (``robot/bin/run --reuse``), it uses the
    environment ``robot/bin/env up`` started instead and leaves it running.
    """

    @keyword
    def start_environment(self, profile: str = "desktop") -> dict:
        """A fresh environment playing `profile`; returns its summary (vault, build, window size …)."""
        s = current()
        if _reuse():
            info = s.attach(profile)
            logger.info(f"reusing the running environment: {info}")
        else:
            build = not os.environ.get("INK_ROBOT_NO_BUILD")
            info = s.start(profile, build=build)
            os.environ["INK_ROBOT_NO_BUILD"] = "1"  # once per run is enough
            logger.info(f"environment: {info}")
        BuiltIn().set_global_variable("${REPO}", str(paths.REPO))
        BuiltIn().set_global_variable("${AZURE URL}", f"http://127.0.0.1:{paths.AZURE_PORT}")
        BuiltIn().set_suite_variable("${VAULT}", info["vault"])
        BuiltIn().set_suite_variable("${ACTIVE PROFILE}", info["profile"])
        return info

    @keyword
    def stop_environment(self) -> None:
        """Stop everything (with ``--reuse``: only disconnect; the live environment keeps running)."""
        s = current()
        if _reuse():
            s.disconnect()
        else:
            s.stop()

    @keyword
    def restart_obsidian(self, killed: bool = False) -> dict:
        """Quit Obsidian and start it again on the same vault (what survives a restart is what was saved).
        ``killed``: it ends without a warning, as when Android ends an app in the background."""
        s = current()
        s.disconnect()
        s.env.restart_obsidian(killed)
        return s.prepare()

    @keyword
    def reload_ink_notebook(self) -> None:
        """Disable and enable the plugin (as after an update), and wait for it to be back."""
        s = current()
        s.eval("async () => { await app.plugins.disablePlugin('ink-notebook'); await app.plugins.enablePlugin('ink-notebook'); return true; }")
        s.wait_for("!!app.plugins.plugins['ink-notebook'] && !!app.viewRegistry.viewByType['ink-notebook']", 30, what="Ink Notebook to load again")
        s.use_mock_papers()

    @keyword
    def environment_should_play(self, profile: str) -> None:
        actual = current().env.state.profile
        if actual != profile:
            raise AssertionError(f"the environment plays {actual!r}, not {profile!r}")

    @keyword
    def get_environment_info(self) -> dict:
        return current().summary()

    @keyword
    def bridge_is_available(self) -> bool:
        """The setup built the Bridge's host (robot/bin/setup without --no-bridge)."""
        try:
            return bool(paths.setup_info().get("bridgeClasspath"))
        except RuntimeError:
            return False

    @keyword
    def capture_failure_artifacts(self) -> None:
        """Attach to the log what a failure needs: a screenshot of Obsidian, the page errors since the test
        began, the vault files it changed and the open ink page. (Called by ``Finish Test`` on failure.)"""
        s = current()
        try:
            if not s.env.running:
                logger.info("no environment is running")
                return
            out = Path(BuiltIn().get_variable_value("${OUTPUT DIR}")) / "failures"
            out.mkdir(parents=True, exist_ok=True)
            name = BuiltIn().get_variable_value("${TEST NAME}", "test")
            f = out / ("".join(c if c.isalnum() else "_" for c in name)[:100] + ".png")
            s.screenshot(str(f))
            b64 = base64.b64encode(f.read_bytes()).decode()
            parts = [f"<p><b>Obsidian when the test failed</b> ({html.escape(str(f))})</p>",
                     f'<img src="data:image/png;base64,{b64}" style="max-width:600px;border:1px solid #888">']
            errs = s.errors()
            if errs:
                parts.append("<p><b>Page errors</b></p><pre>" + html.escape("\n".join(f"[{e['kind']}] {e['text']}" for e in errs[-15:])) + "</pre>")
            t0 = getattr(s, "test_started", time.time() - 60)
            vault = s.env.vault
            changed = sorted(str(p.relative_to(vault)) for p in vault.rglob("*") if p.is_file() and ".obsidian" not in p.parts and p.stat().st_mtime >= t0 - 1)
            if changed:
                parts.append("<p><b>Vault files changed by the test</b></p><pre>" + html.escape("\n".join(changed[:50])) + "</pre>")
            parts.append("<p><b>Open ink page</b></p><pre>" + html.escape(str(s.eval("__t.pageInfo()"))) + "</pre>")
            logger.info("".join(parts), html=True)
        except Exception as e:  # never let artifacts hide the real failure
            logger.warn(f"could not collect failure artifacts: {e}")
