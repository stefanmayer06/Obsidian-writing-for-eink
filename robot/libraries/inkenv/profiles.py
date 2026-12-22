"""The devices the environment can play: desktop Obsidian, Obsidian's tablet layout, and a Boox with the Bridge."""

from __future__ import annotations

from dataclasses import dataclass, field

# A Boox Note Air: 1404 × 1872 px at a device pixel ratio of 2, below a 48 px status bar
BOOX_UA = (
    "Mozilla/5.0 (Linux; Android 12; NoteAir3C Build/2024; wv) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Version/4.0 Chrome/150.0.0.0 Safari/537.36 obsidian/1.14.4"
)


@dataclass(frozen=True)
class Profile:
    name: str
    #: Obsidian's window in CSS px
    width: int
    height: int
    #: device pixel ratio (--force-device-scale-factor)
    dpr: float = 1
    #: Obsidian's tablet layout (app.emulateMobile)
    mobile: bool = False
    #: Ink Notebook's e-ink mode
    eink: bool = False
    #: the Bridge's host runs, and Obsidian plays Android so that Ink Notebook talks to it
    bridge: bool = False
    #: the status bar above Obsidian's window, in CSS px (Android reports events at screen positions)
    status_bar: int = 0
    #: test-hooks config: Platform flags and the user agent
    platform: dict = field(default_factory=dict)
    user_agent: str | None = None
    #: Ink Notebook settings this device starts with (on top of the test defaults)
    settings: dict = field(default_factory=dict)

    def hooks_config(self) -> dict:
        cfg: dict = {"profile": self.name}
        if self.platform:
            cfg["platform"] = self.platform
        if self.user_agent:
            cfg["userAgent"] = self.user_agent
        if self.status_bar:
            cfg["screenOffset"] = [0, self.status_bar]
        return cfg

    def bridge_args(self) -> list[str]:
        """E2eServer's arguments: port, overlay size (the screen below… the whole screen), guess, overlay top, status bar."""
        w = int(self.width * self.dpr)
        bar = int(self.status_bar * self.dpr)
        h = int(self.height * self.dpr) + bar
        return [str(w), str(h), "40", "0", str(bar)]


PROFILES = {
    "desktop": Profile("desktop", 820, 1180),
    "tablet": Profile("tablet", 702, 936, dpr=2, mobile=True),
    "boox": Profile(
        "boox",
        702,
        936,
        dpr=2,
        mobile=True,
        eink=True,
        bridge=True,
        status_bar=24,
        platform={"isAndroidApp": True},
        user_agent=BOOX_UA,
        settings={"einkMode": "on", "fastInk": "auto"},
    ),
}


def get(name: str) -> Profile:
    try:
        return PROFILES[name]
    except KeyError:
        raise ValueError(f"unknown profile {name!r}: one of {', '.join(PROFILES)}") from None
