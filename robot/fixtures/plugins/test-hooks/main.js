/*
 * Test hooks: a test-only plugin the Robot environment installs into its vault, ahead of Ink Notebook.
 * It never ships. It runs before Ink Notebook loads (and again after every window reload) and:
 *
 *  - exposes Obsidian's API module as `window.__obsidian` (the console has no `require("obsidian")`)
 *  - keeps every page error, unhandled rejection and console.error in `window.__testHooks.errors`,
 *    so a live environment can be asked for them at any time
 *  - plays a device, from the config the environment writes into this file per profile (CONFIG below):
 *      platform      flags set on Obsidian's Platform, e.g. {"isAndroidApp": true}
 *      userAgent     what navigator.userAgent says (e.g. a Boox, for Ink Notebook's device detection)
 *      screenOffset  [x, y] CSS px added to clientX/clientY for screenX/screenY: Android's WebView reports
 *                    pen and touch events at their screen position (below the status bar), desktop
 *                    Electron at the window's
 */
const obsidian = require("obsidian");

const hooks = (window.__testHooks = window.__testHooks || { errors: [], config: {} });
window.__obsidian = obsidian;

// Written by the environment when it makes the vault (robot/libraries/inkenv/environment.py). Obsidian's
// tablet layout gives plugins no `fs`, so it cannot be a file read here.
const CONFIG = /*CONFIG*/ null;

const config = (hooks.config = CONFIG || {});

for (const [k, v] of Object.entries(config.platform || {})) obsidian.Platform[k] = v;

if (config.userAgent) {
  const ua = config.userAgent;
  Object.defineProperty(Navigator.prototype, "userAgent", { configurable: true, get: () => ua });
}

if (Array.isArray(config.screenOffset)) {
  const [ox, oy] = config.screenOffset;
  Object.defineProperty(MouseEvent.prototype, "screenX", { configurable: true, get() { return this.clientX + ox; } });
  Object.defineProperty(MouseEvent.prototype, "screenY", { configurable: true, get() { return this.clientY + oy; } });
}

if (!hooks.listening) {
  hooks.listening = true;
  const keep = (kind, text) => {
    hooks.errors.push({ kind, text: String(text).slice(0, 2000), t: Date.now() });
    if (hooks.errors.length > 500) hooks.errors.shift();
  };
  window.addEventListener("error", (e) => keep("pageerror", e.error?.stack || e.message));
  window.addEventListener("unhandledrejection", (e) => keep("unhandledrejection", e.reason?.stack || e.reason));
  const original = console.error.bind(console);
  console.error = (...args) => {
    keep("console.error", args.map((a) => (a instanceof Error ? a.stack : typeof a === "string" ? a : JSON.stringify(a))).join(" "));
    original(...args);
  };
}

// helpers for tests and for exploring a live environment (`robot/bin/env eval '__t.surface().page'`)
window.__t = {
  sleep: (ms) => new Promise((r) => setTimeout(r, ms)),
  async waitFor(fn, timeout = 15000, label = "") {
    const t0 = Date.now();
    let last;
    while (Date.now() - t0 < timeout) {
      try {
        last = await fn();
        if (last) return last;
      } catch (e) {
        last = e;
      }
      await new Promise((r) => setTimeout(r, 50));
    }
    throw new Error(`timeout waiting for ${label} (last: ${last})`);
  },
  plugin: () => app.plugins.plugins["ink-notebook"],
  leaf: () => app.workspace.getMostRecentLeaf(),
  view: () => app.workspace.getMostRecentLeaf()?.view,
  surface: () => app.workspace.getMostRecentLeaf()?.view?.surface,
  read: (p) => app.vault.read(app.vault.getAbstractFileByPath(p)),
  /** Page coordinates of the open ink page → client (CSS) coordinates. */
  toClient(x, y) {
    const s = this.surface();
    const r = s.el.getBoundingClientRect();
    return { x: r.left + s.view.ox + x * s.view.scale, y: r.top + s.view.oy + y * s.view.scale };
  },
  /** The open ink page in numbers (what tests check most). */
  pageInfo() {
    const s = this.surface();
    if (!s) return null;
    const p = s.page;
    return {
      index: s.pageIndex ?? null,
      pages: s.document?.pages?.length ?? null,
      strokes: p.strokes.length,
      texts: p.texts.length,
      images: p.images.length,
      links: p.links.length,
      figures: p.figures.length,
      shapes: p.strokes.filter((st) => st.poly).length,
      fills: p.strokes.filter((st) => st.fill).length,
      paper: p.bg?.kind === "paper" ? p.bg.paper.style : p.bg?.kind ?? null,
      size: [p.w, p.h],
      tool: s.tools.tool,
      selection: s.selectionBounds() ? true : false,
    };
  },
};

module.exports = class TestHooks extends obsidian.Plugin {
  onload() {
    hooks.loadedAt = Date.now();
  }
};
