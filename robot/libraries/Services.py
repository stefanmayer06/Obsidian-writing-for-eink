"""Keywords for the stand-in services: Azure AI Vision (handwriting recognition), arXiv and Hugging Face."""

from __future__ import annotations

import json
import urllib.request

from robot.api.deco import keyword, library

from inkenv import paths

AZURE = f"http://127.0.0.1:{paths.AZURE_PORT}"
PAPERS = f"http://127.0.0.1:{paths.PAPERS_PORT}"


def _post(url: str, body: dict | None = None) -> bytes:
    req = urllib.request.Request(url, data=json.dumps(body or {}).encode(), method="POST", headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return r.read()


def _get(url: str):
    with urllib.request.urlopen(url, timeout=5) as r:
        return json.loads(r.read())


@library(scope="GLOBAL", auto_keywords=False)
class Services:
    """The mock Azure server really looks at the handwriting images it is sent: it finds the ink, groups it
    into lines and words, and labels the lines with the texts a test gives it."""

    @keyword
    def configure_azure(self, responses: list | None = None, mode: str = "ok", fallback=None, pool: list | None = None, reset: bool = True) -> None:
        """`responses`: one list of line texts per image, in order. `pool`: for each image the first texts
        with as many lines as it has. `mode`: ``ok``, ``401`` or ``500``. `fallback`: texts for any image."""
        cfg: dict = {"mode": mode, "responses": responses or [], "fallback": fallback, "reset": bool(reset)}
        if pool is not None:
            cfg["pool"] = pool
        _post(f"{AZURE}/__config", cfg)

    @keyword
    def get_azure_stats(self) -> dict:
        """``requestCount``, ``pending`` responses and ``lastImages`` (what the last images contained)."""
        return _get(f"{AZURE}/__stats")

    @keyword
    def azure_request_count_should_be(self, count: int) -> None:
        n = self.get_azure_stats()["requestCount"]
        if n != int(count):
            raise AssertionError(f"Azure was asked {n} times, not {count}")

    @keyword
    def get_paper_requests(self) -> list:
        """Every request to the mock arXiv / Hugging Face (path and query)."""
        return _get(f"{PAPERS}/__requests")

    @keyword
    def reset_paper_requests(self) -> None:
        _post(f"{PAPERS}/__reset")
