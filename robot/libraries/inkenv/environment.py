"""The running test environment: a fresh vault, the mock services, the Bridge's host and Obsidian.

One environment runs at a time. Its processes outlive the Python process that started them (the live
environment of `robot/bin/env up`), and `robot/run/state.json` says how to find them again.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import paths
from .profiles import Profile, get as get_profile

#: Ink Notebook's settings for every test: no first-run assistant, the mock Azure, fixed folders, no prompts
TEST_SETTINGS = {
    "setupDone": True,
    "azureEndpoint": f"http://127.0.0.1:{paths.AZURE_PORT}",
    "azureKey": "test-key",
    "azureApi": "auto",
    "azureDetectedApi": "",
    "einkMode": "off",
    "fastInk": "off",
    "queue": [],
    "pageLocation": "fixed",
    "folder": "Ink",
    "inkSubfolder": "Attachments",
    "askForPaper": False,
    "askForPageName": False,
    "holdToShape": True,
    "scribbleErase": True,
}


class EnvError(RuntimeError):
    pass


def settings_version() -> int:
    """The settings version of this build (older versions of the settings are migrated on load)."""
    m = re.search(r"SETTINGS_VERSION\s*=\s*(\d+)", (paths.REPO / "src" / "settings.ts").read_text())
    return int(m.group(1)) if m else 1


def build_plugin(typecheck: bool = False) -> str:
    """Build main.js from the working tree (as `npm run build` does; the type check is optional, it is slow)."""
    if typecheck:
        subprocess.run(["npx", "tsc", "--noEmit", "--skipLibCheck"], cwd=paths.REPO, check=True)
    subprocess.run(["node", "esbuild.config.mjs", "production"], cwd=paths.REPO, check=True, stdout=subprocess.DEVNULL)
    return (paths.REPO / "build-id.txt").read_text().strip()


def build_bridge() -> None:
    """Compile the Bridge's classes for its JVM host (Gradle; about a second when nothing changed)."""
    info = paths.setup_info()
    if not info.get("bridgeClasspath"):
        return
    env = {
        **os.environ,
        "JAVA_HOME": str(Path(info["java"]).parent.parent),
        "ANDROID_HOME": info["androidHome"],
        "GRADLE_USER_HOME": os.environ.get("GRADLE_USER_HOME", str(paths.ENV / "gradle")),
    }
    subprocess.run(["./gradlew", "-q", "--console=plain", "writeTestClasspath"], cwd=paths.REPO / "android", env=env, check=True)


def _alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _kill(pid: int | None, grace: float = 3.0) -> None:
    if not _alive(pid):
        return
    try:
        os.killpg(pid, signal.SIGTERM)
    except OSError:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            return
    t0 = time.time()
    while time.time() - t0 < grace and _alive(pid):
        time.sleep(0.1)
    if _alive(pid):
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass


def _http_ok(url: str, timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status < 500
    except Exception:
        return False


def _port_free(port: int) -> bool:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _log_tail(path: Path, lines: int = 6) -> str:
    try:
        return "\n".join(path.read_text(errors="replace").strip().splitlines()[-lines:])
    except OSError:
        return ""


def _wait(pred, timeout: float, what: str, interval: float = 0.2):
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout:
        try:
            last = pred()
            if last:
                return last
        except EnvError:
            raise
        except Exception as e:  # noqa: BLE001 – keep waiting, report the last error
            last = e
        time.sleep(interval)
    raise EnvError(f"timed out after {timeout:.0f}s waiting for {what} (last: {last!r})")


@dataclass
class State:
    profile: str
    vault: str
    cdp_port: int
    pids: dict
    build: str
    started: float

    def save(self) -> None:
        paths.RUN.mkdir(parents=True, exist_ok=True)
        paths.STATE.write_text(json.dumps(self.__dict__, indent=2))

    @staticmethod
    def load() -> "State | None":
        try:
            return State(**json.loads(paths.STATE.read_text()))
        except (OSError, ValueError, TypeError):
            return None


class Environment:
    """Starts, finds and stops the environment's processes, and prepares its vault."""

    def __init__(self) -> None:
        self.state: State | None = State.load()

    # ------------------------------------------------------------------ queries
    @property
    def running(self) -> bool:
        s = self.state
        return bool(s and _alive(s.pids.get("obsidian")) and _http_ok(f"http://127.0.0.1:{s.cdp_port}/json/version"))

    @property
    def profile(self) -> Profile:
        if not self.state:
            raise EnvError("no environment is running")
        return get_profile(self.state.profile)

    @property
    def vault(self) -> Path:
        if not self.state:
            raise EnvError("no environment is running")
        return Path(self.state.vault)

    @property
    def logs(self) -> Path:
        return paths.RUN / "logs"

    # ------------------------------------------------------------------ lifecycle
    def stop(self) -> None:
        s = self.state or State.load()
        if s:
            for name in ("obsidian", "bridge", "azure", "papers"):
                _kill(s.pids.get(name))
        paths.STATE.unlink(missing_ok=True)
        self.state = None

    def start(self, profile: str = "desktop", build: bool = True) -> State:
        """A fresh environment: new vault and Obsidian settings, the services, the Bridge (Boox), Obsidian."""
        prof = get_profile(profile)
        info = paths.setup_info()
        self.stop()
        build_id = build_plugin() if build else self._built()
        if prof.bridge and not info.get("bridgeClasspath"):
            raise EnvError(f"the {prof.name} profile needs the Bridge: run robot/bin/setup without --no-bridge")
        if prof.bridge and build:
            build_bridge()

        run = paths.RUN
        for d in ("vault", "config"):
            shutil.rmtree(run / d, ignore_errors=True)
        self.logs.mkdir(parents=True, exist_ok=True)
        vault = self._make_vault(run / "vault", prof)
        config = self._make_config(run / "config", vault)

        ports = {"Obsidian's DevTools": paths.CDP_PORT, "the mock Azure": paths.AZURE_PORT, "the mock arXiv": paths.PAPERS_PORT}
        if prof.bridge:
            ports["the Bridge"] = paths.BRIDGE_PORT
        taken = [f"{port} ({what})" for what, port in ports.items() if not _port_free(port)]
        if taken:
            raise EnvError(f"port{'s' if len(taken) > 1 else ''} {', '.join(taken)} in use by another program (`ss -ltnp` shows which); stop it and try again")

        pids: dict = {}
        pids["azure"] = self._spawn("azure", ["node", str(paths.REPO / "e2e/scripts/mock-azure.mjs")], env={"PORT": str(paths.AZURE_PORT)}, cwd=paths.REPO / "e2e")
        pids["papers"] = self._spawn("papers", ["node", str(paths.MOCKS / "mock-papers.mjs")], env={"PORT": str(paths.PAPERS_PORT)}, cwd=paths.REPO / "e2e")
        if prof.bridge:
            cp = Path(info["bridgeClasspath"]).read_text().strip()
            pids["bridge"] = self._spawn(
                "bridge",
                [info["java"], "-cp", cp, "io.github.stefanmayer06.inkbridge.E2eServer", str(paths.BRIDGE_PORT), *prof.bridge_args()],
            )
        env = {
            "XDG_CONFIG_HOME": str(config),
            "LD_LIBRARY_PATH": ":".join(p for p in (info["libraryPath"], os.environ.get("LD_LIBRARY_PATH", "")) if p),
            "FONTCONFIG_FILE": info["fontconfig"],
            "ELECTRON_DISABLE_SECURITY_WARNINGS": "1",
        }
        args = [
            info["obsidian"],
            "--no-sandbox",
            "--disable-gpu",
            # no GPU process to lose: with several Electron apps on a small machine it could fail to start,
            # and Chromium then quits ("GPU process isn't usable")
            "--in-process-gpu",
            "--ozone-platform=headless",
            f"--remote-debugging-port={paths.CDP_PORT}",
            f"--force-device-scale-factor={prof.dpr:g}",
            f"--window-size={prof.width},{prof.height}",
        ]
        (paths.RUN / "obsidian-launch.json").write_text(json.dumps({"args": args, "env": env}))
        pids["obsidian"] = self._spawn("obsidian", args, env=env)
        self.state = State(profile=prof.name, vault=str(vault), cdp_port=paths.CDP_PORT, pids=pids, build=build_id, started=time.time())
        self.state.save()

        self._wait_for("azure", lambda: _http_ok(f"http://127.0.0.1:{paths.AZURE_PORT}/__stats"), 15, "the mock Azure server")
        self._wait_for("papers", lambda: _http_ok(f"http://127.0.0.1:{paths.PAPERS_PORT}/__requests"), 15, "the mock papers server")
        if prof.bridge:
            self._wait_for("bridge", lambda: "listening" in (self.logs / "bridge.log").read_text(), 30, "the Bridge's host")
        self._wait_for("obsidian", lambda: self._page_listed(), 60, "Obsidian's window")
        return self.state

    def _wait_for(self, name: str, pred, timeout: float, what: str) -> None:
        """Wait for a process of the environment to be ready; if it quits, say so with the end of its log."""

        def ready():
            if not _alive(self.state.pids.get(name)):
                raise EnvError(f"{what} quit on start; the end of {self.logs / (name + '.log')}:\n{_log_tail(self.logs / (name + '.log'))}")
            return pred()

        try:
            _wait(ready, timeout, what)
        except EnvError as e:
            if "quit on start" in str(e):
                raise
            raise EnvError(f"{e}\nthe end of {self.logs / (name + '.log')}:\n{_log_tail(self.logs / (name + '.log'))}") from None

    def check_alive(self) -> None:
        """Raise if Obsidian (or another part of the environment) has quit, with the end of its log."""
        if not self.state:
            raise EnvError("no environment is running")
        for name, pid in self.state.pids.items():
            if not _alive(pid):
                raise EnvError(f"{name} has quit; the end of {self.logs / (name + '.log')}:\n{_log_tail(self.logs / (name + '.log'))}")

    def restart_obsidian(self, killed: bool = False) -> None:
        """Quit Obsidian (`killed`: end it without a warning, as Android does) and start it again with the
        same vault and settings."""
        if not self.state:
            raise EnvError("no environment is running")
        launch = json.loads((paths.RUN / "obsidian-launch.json").read_text())
        if killed:
            os.killpg(self.state.pids["obsidian"], signal.SIGKILL)
        else:
            _kill(self.state.pids.get("obsidian"))
        _wait(lambda: not _http_ok(f"http://127.0.0.1:{self.state.cdp_port}/json/version"), 20, "Obsidian to quit")
        self.state.pids["obsidian"] = self._spawn("obsidian", launch["args"], env=launch["env"])
        self.state.save()
        self._wait_for("obsidian", lambda: self._page_listed(), 60, "Obsidian's window")

    def _built(self) -> str:
        if not (paths.REPO / "main.js").exists():
            raise EnvError("main.js is missing: build the plugin (npm run build), or start without --no-build")
        f = paths.REPO / "build-id.txt"
        return f.read_text().strip() if f.exists() else "unknown"

    def _page_listed(self) -> bool:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{paths.CDP_PORT}/json/list", timeout=1) as r:
                return any("index.html" in t.get("url", "") for t in json.load(r))
        except Exception:
            return False

    def _spawn(self, name: str, args: list[str], env: dict | None = None, cwd: Path | None = None) -> int:
        log = open(self.logs / f"{name}.log", "w")
        p = subprocess.Popen(
            args,
            cwd=cwd or paths.REPO,
            env={**os.environ, **(env or {})},
            stdout=log,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
        return p.pid

    # ------------------------------------------------------------------ vault and Obsidian settings
    def _make_vault(self, vault: Path, prof: Profile) -> Path:
        shutil.copytree(paths.FIXTURES / "vault", vault)
        obs = vault / ".obsidian"
        plugins = obs / "plugins"
        ink = plugins / "ink-notebook"
        ink.mkdir(parents=True, exist_ok=True)
        for f in ("main.js", "manifest.json", "styles.css"):
            shutil.copy2(paths.REPO / f, ink / f)
        # the test settings: no first-run assistant, the mock services, no prompts
        (ink / "data.json").write_text(json.dumps({"settingsVersion": settings_version(), **TEST_SETTINGS, **prof.settings}, indent=2))
        hooks = plugins / "test-hooks"
        shutil.copytree(paths.FIXTURES / "plugins" / "test-hooks", hooks)
        # the config goes into main.js: Obsidian's tablet layout lets plugins read no files synchronously
        config = json.dumps(prof.hooks_config())
        main = hooks / "main.js"
        main.write_text(main.read_text().replace("/*CONFIG*/ null", f"/*CONFIG*/ {config}", 1))
        # test hooks first: they set up the device before Ink Notebook loads
        (obs / "community-plugins.json").write_text(json.dumps(["test-hooks", "ink-notebook"]))
        # settings in the main window (Obsidian 1.14 opens them in a window of their own), where the tests see them
        (obs / "app.json").write_text(json.dumps({"promptDelete": False, "alwaysUpdateLinks": True, "settingsPopoutWindow": False}))
        return vault

    def _make_config(self, config: Path, vault: Path) -> Path:
        d = config / "obsidian"
        d.mkdir(parents=True, exist_ok=True)
        (d / "obsidian.json").write_text(
            json.dumps({"vaults": {"robotvault000001": {"path": str(vault), "ts": int(time.time() * 1000), "open": True}}, "updateDisabled": True})
        )
        return config
