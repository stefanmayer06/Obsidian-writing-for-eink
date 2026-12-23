"""Where everything lives: the repository, the environment robot/bin/setup built, the running environment."""

from __future__ import annotations

import json
from pathlib import Path

ROBOT = Path(__file__).resolve().parents[2]
REPO = ROBOT.parent
ENV = ROBOT / ".env"
RUN = ENV / "run"
STATE = RUN / "state.json"
FIXTURES = ROBOT / "fixtures"
MOCKS = ROBOT / "mocks"
RESULTS = ROBOT / "results"

# Ports of the environment, away from the ones the older e2e scripts and dev servers use (8765, 8769, 9222),
# so both can run at once. Only the Bridge's is fixed: Ink Notebook connects to 47613, as on a tablet.
CDP_PORT = 9250
AZURE_PORT = 18765
PAPERS_PORT = 18769
MODEL_PORT = 18770
BRIDGE_PORT = 47613


def setup_info() -> dict:
    """What robot/bin/setup found or installed (paths of Obsidian, Java, the Bridge's classpath …)."""
    f = ENV / "env.json"
    if not f.exists():
        raise RuntimeError("The test environment is not set up yet: run robot/bin/setup")
    return json.loads(f.read_text())
