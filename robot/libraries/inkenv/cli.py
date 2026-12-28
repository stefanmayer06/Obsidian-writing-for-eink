"""`robot/bin/env` (a live environment to explore) and `robot/bin/run` (the Robot suites).

    env up [--profile desktop|tablet|boox] [--no-build]   start a fresh environment and leave it running
    env down                                              stop it
    env status                                            what runs, and Ink Notebook's state
    env eval '<js>'                                       run JavaScript in Obsidian, print the result as JSON
    env shot [file.png]                                   a screenshot (default robot/results/shots/<time>.png)
    env pen x,y x,y … [--side] [--client]                 a pen stroke on the open ink page (page coordinates)
    env cmd <command-id>                                  run an Obsidian command (e.g. ink-notebook:new-page)
    env open <path>                                       open a vault file
    env errors                                            page errors and console.error since start
    env logs [obsidian|azure|papers|bridge]               the end of a process's log
    env firmware                                          (boox) the Bridge's last firmware request

    run [--profile P] [--reuse] [--no-build] [--offline] [robot options] [suites…]
        robot/bin/run                     every suite
        robot/bin/run -i smoke            by tag
        robot/bin/run robot/suites/20_pen_tools
        robot/bin/run --reuse -t "Erase*" use the environment `env up` started (fast, keeps it running)
        robot/bin/run --offline -i on-device   in a sandbox without a way out: nothing could be sent
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import paths


#: Runs a command in a network of its own (Linux, unprivileged user namespaces) that has localhost and an
#: interface that leads nowhere. That one only makes Obsidian believe it is online, until a suite takes it down.
OFFLINE = """ip link set lo up &&
{ ip link add "$INK_ROBOT_OFFLINE_IF" type dummy || ip link add "$INK_ROBOT_OFFLINE_IF" type veth peer name peer0; } &&
ip addr add 10.9.9.2/24 dev "$INK_ROBOT_OFFLINE_IF" && ip link set "$INK_ROBOT_OFFLINE_IF" up &&
ip route add default via 10.9.9.1 && exec "$@" """


def _print(value) -> None:
    print(value if isinstance(value, str) else json.dumps(value, indent=2, ensure_ascii=False))


def env_main(argv: list[str]) -> int:
    from .environment import build_plugin  # noqa: F401 – imported for its side effects on errors early
    from .input import Pen
    from .session import current

    ap = argparse.ArgumentParser(prog="robot/bin/env", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    up = sub.add_parser("up")
    up.add_argument("--profile", default="desktop")
    up.add_argument("--no-build", action="store_true")
    sub.add_parser("down")
    sub.add_parser("status")
    ev = sub.add_parser("eval")
    ev.add_argument("code")
    sh = sub.add_parser("shot")
    sh.add_argument("file", nargs="?")
    pn = sub.add_parser("pen")
    pn.add_argument("points", nargs="+")
    pn.add_argument("--side", action="store_true")
    pn.add_argument("--client", action="store_true", help="the points are window coordinates, not page coordinates")
    cm = sub.add_parser("cmd")
    cm.add_argument("id")
    op = sub.add_parser("open")
    op.add_argument("path")
    sub.add_parser("errors")
    lg = sub.add_parser("logs")
    lg.add_argument("name", nargs="?", default="obsidian")
    sub.add_parser("firmware")
    a = ap.parse_args(argv)

    s = current()
    if a.cmd == "up":
        t0 = time.time()
        s.start(a.profile, build=not a.no_build)
        info = s.summary()
        info["startedIn"] = f"{time.time() - t0:.1f}s"
        _print(info)
        s.disconnect()
        return 0
    if a.cmd == "down":
        s.stop()
        _print("stopped")
        return 0
    if a.cmd == "logs":
        f = paths.RUN / "logs" / f"{a.name}.log"
        print(f.read_text()[-6000:] if f.exists() else f"no log {f}")
        return 0
    if not s.env.running:
        print("no environment is running: robot/bin/env up [--profile desktop|tablet|boox]", file=sys.stderr)
        return 1
    try:
        if a.cmd == "status":
            info = s.summary()
            info["page"] = s.eval("__t.pageInfo()")
            info["openFile"] = s.eval("app.workspace.getActiveFile()?.path ?? null")
            info["errors"] = len(s.errors(since_mark=False))
            info["pids"] = s.env.state.pids
            _print(info)
        elif a.cmd == "eval":
            _print(s.eval(a.code))
        elif a.cmd == "shot":
            out = Path(a.file) if a.file else paths.RESULTS / "shots" / time.strftime("%Y%m%d-%H%M%S.png")
            out.parent.mkdir(parents=True, exist_ok=True)
            _print(s.screenshot(str(out)))
        elif a.cmd == "pen":
            pts = [tuple(float(v) for v in p.split(",")) for p in a.points]
            Pen(s).stroke(pts, page_coords=not a.client, side=a.side)
            time.sleep(0.3)
            _print(s.eval("__t.pageInfo()"))
        elif a.cmd == "cmd":
            _print(s.eval("(id) => app.commands.executeCommandById(id)", a.id))
        elif a.cmd == "open":
            _print(s.eval("async (p) => { const f = app.vault.getAbstractFileByPath(p); if (!f) return 'no such file'; await app.workspace.getLeaf(false).openFile(f); return p; }", a.path))
        elif a.cmd == "errors":
            _print(s.errors(since_mark=False))
        elif a.cmd == "firmware":
            from .bridge import Firmware

            _print(Firmware(s).last())
    finally:
        s.disconnect()
    return 0


def run_main(argv: list[str]) -> int:
    profile = None
    reuse = False
    build = True
    offline = False
    rest: list[str] = []
    it = iter(argv)
    for x in it:
        if x == "--profile":
            profile = next(it)
        elif x == "--reuse":
            reuse = True
        elif x == "--no-build":
            build = False
        elif x == "--offline":
            offline = True
        elif x in ("-h", "--help"):
            print(__doc__)
            return 0
        else:
            rest.append(x)
    paths.setup_info()  # set up?
    if offline and reuse:
        print("--offline starts its own environment: it cannot be used with --reuse", file=sys.stderr)
        return 2
    if build and not reuse:
        from .environment import build_bridge, build_plugin

        print(f"plugin build {build_plugin()}")
        build_bridge()
    out = paths.RESULTS / time.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    latest = paths.RESULTS / "latest"
    if latest.is_symlink() or latest.exists():
        latest.unlink()
    latest.symlink_to(out.name)
    has_target = any(not r.startswith("-") and (Path(r).exists()) for r in rest)
    cmd = [
        sys.executable,
        "-m",
        "robot",
        "--outputdir",
        str(out),
        "--pythonpath",
        str(paths.ROBOT / "libraries"),
        "--variable",
        f"REUSE:{reuse}",
        "--listener",
        "inkenv.listener.Listener",
        # tests of known bugs: skipped while they fail, so they show up again once fixed
        "--skiponfailure",
        "known-issue",
        "--consolewidth",
        "100",
    ]
    if profile:
        cmd += ["--variable", f"PROFILE:{profile}"]
    cmd += rest
    if not has_target:
        cmd.append(str(paths.ROBOT / "suites"))
    env = {**os.environ, "INK_ROBOT_NO_BUILD": "1"}
    if offline:
        env["INK_ROBOT_OFFLINE_IF"] = "wlan0"
        cmd = ["unshare", "--user", "--map-root-user", "--net", "bash", "-c", OFFLINE, "offline", *cmd]
    return subprocess.call(cmd, env=env)


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in ("env", "run"):
        print(__doc__)
        return 2
    return env_main(sys.argv[2:]) if sys.argv[1] == "env" else run_main(sys.argv[2:])


if __name__ == "__main__":
    sys.exit(main())
