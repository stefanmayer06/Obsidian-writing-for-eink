"""A Robot listener: marks where each test begins (page errors, changed files), for `Console Should Be
Clean` and for the failure artifacts `Capture Failure Artifacts` attaches in the test teardown."""

from __future__ import annotations

import time


class Listener:
    ROBOT_LISTENER_API_VERSION = 3

    def start_test(self, data, result) -> None:
        try:
            from .session import current

            s = current()
            s.test_started = time.time()
            if s.page and not s.page.is_closed():
                s.mark_errors()
        except Exception:
            pass
