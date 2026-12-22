// End-to-end test of on-device handwriting recognition inside a real Obsidian:
// download the model in the settings, write a whole notebook, read it without
// any connection, and keep the pen fast meanwhile. There is no fake server: the
// text comes from the model. Run it in a sandbox without a network
// (scripts/offline.sh) to be sure that nothing is sent anywhere.
//
//   node scripts/local.mjs
//   INK_LINES=lines.json node scripts/local.mjs   also a page of real pen data:
//       [{"text": "…", "strokes": [[[x, y], …], …]}, …]
import { chromium } from "playwright-core";
import { execFileSync } from "child_process";
import fs from "fs";
import http from "http";
import path from "path";
import { handwriting } from "./handwriting.mjs";

const E2E = path.resolve(path.dirname(new URL(import.meta.url).pathname), "..");
const SHOTS = path.join(E2E, "shots", "local");
fs.mkdirSync(SHOTS, { recursive: true });
const packSource = fs.readFileSync(path.join(E2E, "..", "src/core/handwriting/pack.ts"), "utf8");
const PACK = `handwriting-${/PACK_VERSION = (\d+)/.exec(packSource)[1]}.pack`;

const browser = await chromium.connectOverCDP("http://127.0.0.1:9222");
const page = browser.contexts().flatMap((c) => c.pages()).find((p) => p.url().includes("index.html"));
const cdp = await page.context().newCDPSession(page);
const errors = [];
page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
page.on("console", (m) => {
  if (m.type() === "error") errors.push(`console.error: ${m.text()}`);
  if (m.text().includes("Ink Notebook")) console.log(`   [console.${m.type()}] ${m.text().slice(0, 300)}`);
});
let failures = 0;
function check(name, cond, detail = "") {
  if (!cond) failures++;
  console.log(`  ${cond ? "✓" : "✗"} ${name}${detail !== "" && (!cond || typeof detail === "number") ? ` (${detail})` : ""}`);
}
const ev = (fn, arg) => page.evaluate(fn, arg);
const sleep = (ms) => page.waitForTimeout(ms);
const shot = async (name) => {
  await sleep(500);
  await page.screenshot({ path: path.join(SHOTS, name) });
};

// ---- the model, served like GitHub does (first a damaged copy)
let serve = "damaged";
let packRequests = 0;
const packServer = http.createServer((req, res) => {
  packRequests++;
  const data = fs.readFileSync(path.join(E2E, "..", "models", PACK));
  if (serve === "damaged") data[data.length >> 1] ^= 1;
  res.writeHead(200, { "content-type": "application/octet-stream" });
  res.end(data);
});
await new Promise((r) => packServer.listen(8770, "127.0.0.1", r));

await ev(() => {
  window.__t = {
    sleep: (ms) => new Promise((r) => setTimeout(r, ms)),
    async waitFor(fn, timeout = 15000, label = "") {
      const t0 = Date.now();
      let last;
      while (Date.now() - t0 < timeout) {
        last = await Promise.resolve().then(fn).catch((e) => e);
        if (last && !(last instanceof Error)) return last;
        await new Promise((r) => setTimeout(r, 50));
      }
      throw new Error(`timeout waiting for ${label} (last: ${last})`);
    },
    plugin: () => app.plugins.plugins["ink-notebook"],
    view: () => app.workspace.getMostRecentLeaf()?.view,
    surface: () => app.workspace.getMostRecentLeaf()?.view?.surface,
    read: (p) => app.vault.read(app.vault.getAbstractFileByPath(p)),
    shows: (type, file) => {
      const v = __t.view();
      return v && v.getViewType() === type && (!file || v.file?.path === file) && (type !== "ink-notebook" || v.inkFile);
    },
  };
  // every request made from the window: by the page itself, and Obsidian's requestUrl (sent by the main process)
  window.__requests = [];
  const note = (url) => {
    if (/^(https?|wss?):/.test(String(url))) window.__requests.push(String(url));
  };
  const { ipcRenderer } = window.require("electron");
  const send = ipcRenderer.send.bind(ipcRenderer);
  ipcRenderer.send = (channel, ...args) => {
    if (channel === "request-url") note(args.map((a) => a?.url ?? a).find((a) => /^https?:/.test(String(a))));
    return send(channel, ...args);
  };
  const { fetch, XMLHttpRequest, WebSocket } = window;
  window.fetch = (r, ...a) => (note(r?.url ?? r), fetch(r, ...a));
  const open = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (method, url, ...a) {
    note(url);
    return open.call(this, method, url, ...a);
  };
  window.WebSocket = class extends WebSocket {
    constructor(url, ...a) {
      note(url);
      super(url, ...a);
    }
  };
  // how long the window was blocked
  window.__long = [];
  new PerformanceObserver((l) => l.getEntries().forEach((e) => window.__long.push(Math.round(e.duration)))).observe({ entryTypes: ["longtask"] });
});

const state = {};
const show = (type, file, timeout = 15000) => ev(({ type, file, timeout }) => __t.waitFor(() => !!__t.shows(type, file), timeout, `${type} ${file}`), { type, file, timeout }).then(() => sleep(150));
const mapping = () =>
  ev(() => {
    const s = __t.surface();
    const r = s.el.getBoundingClientRect();
    return { l: r.left, t: r.top, k: s.view.scale, ox: s.view.ox, oy: s.view.oy };
  });
/** Draw with the pen: real pointer events with pressure, as fast as they are taken. */
async function pen(pts, m) {
  const at = (i) => ({ x: m.l + m.ox + pts[i][0] * m.k, y: m.t + m.oy + pts[i][1] * m.k });
  const base = { pointerType: "pen", button: "left", buttons: 1 };
  await cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", ...at(0), pointerType: "pen", buttons: 0, force: 0 });
  await cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", ...at(0), clickCount: 1, force: 0.4, ...base });
  // several per frame, like a digitizer
  for (let i = 1; i < pts.length; i += 6) {
    await Promise.all(pts.slice(i, i + 6).map((_, k) => cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", ...at(i + k), force: 0.5, ...base })));
  }
  await cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", ...at(pts.length - 1), clickCount: 1, force: 0, ...base, buttons: 0 });
}
/** Put strokes on a page of the notebook. */
const addInk = (index, strokes) =>
  ev(
    ({ index, strokes }) => {
      const s = __t.surface();
      while (s.document.pages.length <= index) s.addPage("end");
      s.goTo(index);
      const p = s.page;
      const add = strokes.map((pts) => ({ id: `t${Math.random().toString(36).slice(2, 11)}`, pen: "fountain", color: "#000000", width: 1.8, pts: Float32Array.from(pts) }));
      s.commitPage({ ...p, strokes: [...p.strokes, ...add] }, "all");
    },
    { index, strokes },
  );
const clickToolbar = async (selector) => {
  await ev(() => document.querySelectorAll(".notice").forEach((n) => n.remove()));
  await page.click(`.workspace-leaf.mod-active ${selector}`, { timeout: 5000 });
};
/** Flip to the text page as with the button; ms until it is shown. */
async function flip(text, timeout = 30000) {
  await ev(() => document.querySelectorAll(".notice").forEach((n) => n.remove()));
  return ev(
    async ({ text, timeout }) => {
      const t0 = performance.now();
      document.querySelector(".workspace-leaf.mod-active .ink-tb-text").click();
      while (!__t.shows("markdown", text)) {
        if (performance.now() - t0 > timeout) throw new Error("the text page did not open");
        await new Promise((r) => setTimeout(r, 5));
      }
      return Math.round(performance.now() - t0);
    },
    { text, timeout },
  );
}
const stats = () => ev(() => ({ ...__t.plugin().localOcr.stats }));
const idle = async () => {
  await sleep(1500); // the pen has to rest before it is read
  await ev(async () => {
    const o = __t.plugin().ocr;
    await __t.waitFor(async () => (await o.settled(), await __t.sleep(400), o.reading.size === 0), 120000, "the handwriting to be read");
  });
};

function distance(a, b) {
  let p = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    const c = [i];
    for (let j = 1; j <= b.length; j++) c.push(Math.min(p[j] + 1, c[j - 1] + 1, p[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)));
    p = c;
  }
  return p[b.length];
}
/** Only the words of the transcript: no markers, lists, headings. */
const plain = (md) =>
  md
    .replace(/^---\n[\s\S]*?\n---\n/, "")
    .replace(/%%[\s\S]*?%%/g, " ")
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/^>.*$/gm, " ")
    .replace(/^\s*(#+|[-*]( \[.\])?|\d+\.)\s/gm, " ")
    .replace(/\s+/g, " ")
    .trim();
const accuracy = (truth, got) => {
  const t = truth.join(" ").replace(/(^|\s)-\s/g, " ").replace(/\s+/g, " ").trim();
  return { chars: Math.round(1000 * (1 - distance(t, got) / t.length)) / 10, words: Math.round(1000 * (1 - distance(t.split(" "), got.split(" ")) / t.split(" ").length)) / 10 };
};

// ---- what is written: a notebook of six pages
const PAGES = [
  ["Project meeting notes", "", "We talked about the new release and", "what still has to be done before the", "end of the month. The most important", "point is the speed of the pen.", "", "- send the plan to the team", "- write a short test for every page", "- ask for more time if we need it", "", "The next meeting is on Monday morning.", "Everyone should bring one good idea", "and one question about the project."],
  ["Reading a book", "", "The first part is about the history of", "paper and how people learned to write", "letters by hand. It took a long time", "before books were cheap enough for", "everyone to buy.", "", "The second part explains how printing", "changed the world. More people could", "read, and ideas moved much faster from", "one country to another."],
  ["Garden in spring", "", "The apple tree needs more water this", "year because the winter was very dry.", "We should also plant some flowers near", "the old stone wall.", "", "- buy seeds and good earth", "- repair the small gate", "- clean the garden house", "", "In the evening the light behind the", "house is beautiful."],
  ["Notes for the lecture", "", "Energy cannot be created or destroyed.", "It only changes from one form into", "another. When a ball falls down it", "becomes faster and faster until it", "hits the ground.", "", "Heat always moves from the warm side", "to the cold side. This is why a cup", "of coffee gets cold on the table."],
  ["Travel plan", "", "We leave early in the morning and take", "the train to the coast. The hotel is", "close to the beach, so we do not need", "a car.", "", "- check the weather", "- print the tickets", "- pack warm clothes", "", "On the second day we want to walk", "along the river and visit the museum."],
  ["Ideas", "", "A good tool should stay out of the way.", "You pick up the pen and write, and the", "words are there when you look for them.", "", "Nothing should wait for a network and", "nothing should leave the tablet."],
];
const PITCH = 62;
const lineInk = (text, y, seed) => handwriting(text, { x: 95, y, size: 1.5, seed, spacing: 1.1 }).strokes;
const inkOf = (lines, seed) => lines.flatMap((t, i) => (t ? lineInk(t, 170 + i * PITCH, seed * 100 + i) : []));

const steps = {};
steps.setup = async () => {
  console.log("\n▶ setup");
  await ev(async () => {
    const win = window.require("@electron/remote").getCurrentWindow();
    win.unmaximize();
    win.setBounds({ x: 0, y: 0, width: 820, height: 1180 });
    const p = __t.plugin();
    Object.assign(p.settings, { setupDone: true, einkMode: "on", queue: [], pageLocation: "fixed", folder: "Ink", inkSubfolder: "Attachments", askForPaper: false, askForPageName: false });
    await p.saveSettings();
    p.applyInkSettings();
    p.localOcr.urls = [`http://127.0.0.1:8770/model`];
    app.workspace.leftSplit.collapse();
    app.workspace.rightSplit.collapse();
  });
  for (let i = 0; i < 4 && (await ev(() => document.querySelectorAll(".modal-container").length)) > 0; i++) await page.keyboard.press("Escape");
  const info = await ev(() => ({ online: navigator.onLine, recognition: __t.plugin().settings.recognition, installed: __t.plugin().localOcr.installed, key: __t.plugin().settings.azureKey }));
  check("Azure stays the default; there is no key and no model yet", info.recognition === "azure" && !info.installed && info.key === "", JSON.stringify(info));
};

steps.download = async () => {
  console.log("\n▶ choose on-device recognition in the settings and download the model");
  await ev(() => __t.plugin().openSettings());
  // on the desktop the settings have a window of their own (Obsidian 1.13+)
  let win = page;
  for (let i = 0; i < 50; i++) {
    for (const p of browser.contexts().flatMap((c) => c.pages())) if ((await p.locator(".setting-item").count().catch(() => 0)) > 0) win = p;
    if ((await win.locator(".setting-item").count()) > 0) break;
    await sleep(200);
  }
  const setting = (name) => win.locator(".setting-item", { has: win.locator(".setting-item-name", { hasText: new RegExp(`^${name}`) }) });
  const shotSettings = async (name) => {
    await setting("Read handwriting with").evaluate((e) => e.scrollIntoView({ block: "start" }));
    await sleep(500);
    await win.screenshot({ path: path.join(SHOTS, name) });
  };
  await setting("Read handwriting with").locator("select:not(.is-measuring)").selectOption("local");
  await setting("Handwriting model").waitFor({ timeout: 5000 });
  check("the Azure settings give way to those of the device", (await setting("Azure key").count()) === 0 && (await setting("Language of your notes").count()) === 1);
  await shotSettings("01-settings-download.png");
  await setting("Handwriting model").locator("button").click();
  // the notice is in the window in use
  await Promise.any([win, page].map((w) => w.locator(".notice", { hasText: "damaged" }).first().waitFor({ timeout: 15000 })));
  check("a damaged download is refused", !(await ev(() => __t.plugin().localOcr.installed)));
  await ev(() => document.querySelectorAll(".notice").forEach((n) => n.remove()));
  serve = "ok";
  await setting("Handwriting model").locator("button").click();
  await ev(() => __t.waitFor(() => __t.plugin().localOcr.installed && !__t.plugin().localOcr.isDownloading, 30000, "the model"));
  await setting("Handwriting model").locator("button", { hasText: "Remove" }).waitFor({ timeout: 5000 });
  check("the model is on the device after one download", packRequests === 2, packRequests);
  await shotSettings("02-settings-installed.png");
  await ev(() => {
    app.setting.close();
    window.require("@electron/remote").getCurrentWindow().focus();
  });
  packServer.closeAllConnections();
  await new Promise((r) => packServer.close(r));
  // in the sandbox of offline.sh: pull the plug
  const wire = process.env.OFFLINE_IF;
  if (wire) {
    execFileSync("ip", ["link", "set", wire, "down"]);
    check("the network is gone, and Obsidian knows", await ev(() => __t.waitFor(() => !navigator.onLine, 10000, "offline").catch(() => false)));
  }
  const seen = await ev(() => window.__requests.splice(0));
  check("(the test sees the requests Obsidian makes)", seen.filter((u) => u.includes(":8770/")).length === 2, seen.join(" "));
};

steps.write = async () => {
  console.log("\n▶ write a page with the pen while it is read");
  // (returns nothing: a file of Obsidian drags the whole app along when it is sent here)
  await ev(async () => void (await __t.plugin().switcher.createPage({ name: "Notebook" })));
  await show("ink-notebook");
  state.drawing = await ev(() => __t.view().file.path);
  state.text = await ev(() => __t.plugin().pairs.textFor(__t.view().file).path);
  // the time the page takes for a movement of the pen
  await ev(() => {
    __t.surface().setTools({ tool: "pen" });
    const input = __t.surface().input;
    const orig = input.onMove.bind(input);
    window.__moves = [];
    input.onMove = (e) => {
      const t0 = performance.now();
      orig(e);
      window.__moves.push(performance.now() - t0);
    };
  });
  const m = await mapping();
  const lines = PAGES[0];
  // the first lines with real pen events, the rest of the page at once
  const byHand = 4;
  await ev(() => (window.__long.length = 0));
  for (let i = 0; i < byHand; i++) {
    if (!lines[i]) continue;

    for (const s of lineInk(lines[i], 170 + i * PITCH, 100 + i)) {
      const pts = [];
      for (let k = 0; k < s.length; k += 12) pts.push([s[k], s[k + 1]]);
      pts.push([s[s.length - 3], s[s.length - 2]]);
      await pen(pts, m);
    }
    await sleep(1400); // a short rest: what is there is read now, while the next line is written
  }
  const t = await ev(() => {
    const a = window.__moves.slice().sort((x, y) => x - y);
    return { n: a.length, median: a[a.length >> 1], p99: a[Math.floor(a.length * 0.99)], long: window.__long.slice() };
  });
  const read = (await stats()).lines;
  check(`lines were read while the pen was writing (${read} readings)`, read >= 2);
  check(`the pen is not slowed down: ${t.n} movements, median ${t.median.toFixed(2)} ms, 99% under ${t.p99.toFixed(1)} ms`, t.median < 2 && t.p99 < 12);
  check(`the window was never blocked for long (long tasks: ${t.long.join(", ") || "none"} ms)`, t.long.every((d) => d < 200));
  await addInk(0, lines.slice(byHand).flatMap((l, i) => (l ? lineInk(l, 170 + (byHand + i) * PITCH, 100 + byHand + i) : [])));
  await idle();
  await shot("03-ink-page.png");
};

steps.flip = async () => {
  console.log("\n▶ turn to the text page");
  const before = await stats();
  const ms = await flip(state.text);
  const after = await stats();
  check(`the text is there at once: ${ms} ms, nothing left to read (${after.lines - before.lines})`, ms < 1500 && after.lines === before.lines);
  const md = await ev((p) => __t.read(p), state.text);
  console.log(md.replace(/^/gm, "      "));
  const a = accuracy(PAGES[0], plain(md));
  check(`read correctly: ${a.chars}% of the characters, ${a.words}% of the words`, a.chars >= 90);
  check("the list is a list", (md.match(/^- /gm) ?? []).length === 3);
  await sleep(500);
  await shot("04-text-page.png");
};

steps.notebook = async () => {
  console.log("\n▶ a whole notebook");
  await page.click(".workspace-leaf.mod-active .ink-bookmark-ink", { timeout: 5000 });
  await show("ink-notebook", state.drawing);
  for (let i = 1; i < PAGES.length; i++) await addInk(i, inkOf(PAGES[i], i + 1));
  // read all of it again, from nothing: as if the notebook came from another device
  await ev(async () => {
    const p = __t.plugin();
    await __t.view().save();
    await p.ocr.settled();
    p.localOcr.stop();
    p.ocr.cache.clear();
    p.localOcr.stats.lines = p.localOcr.stats.ms = 0;
    window.__long.length = 0;
  });
  const lines = PAGES.flat().filter(Boolean).length;
  const t0 = Date.now();
  const ms = await flip(state.text, 60000);
  const complete = () => ev((d) => __t.plugin().sync.status.get(d)?.state === "idle" && !__t.plugin().settings.queue.includes(d), state.drawing);
  while (!(await complete()) && Date.now() - t0 < 180000) await sleep(200);
  const total = (Date.now() - t0) / 1000;
  const s = await stats();
  const md = await ev((p) => __t.read(p), state.text);
  fs.writeFileSync(path.join(SHOTS, "notebook.md"), md);
  const a = accuracy(PAGES.flat(), plain(md));
  check(`all ${PAGES.length} pages (${lines} lines) are text ${total.toFixed(1)} s after opening an unread notebook`, await complete());
  check(`the text page does not wait for all of it: it opened after ${(ms / 1000).toFixed(1)} s`, ms < 5000);
  check(`${s.lines} lines read, ${Math.round(s.ms / s.lines)} ms each`, s.lines >= lines * 0.9);
  check(`read correctly: ${a.chars}% of the characters, ${a.words}% of the words`, a.chars >= 90);
  check("nothing is left as a picture", !/ink-status|ink-figure/.test(md), md.slice(0, 600));
  const long = await ev(() => window.__long.slice());
  check(`the window stayed usable (longest task ${Math.max(0, ...long)} ms)`, Math.max(0, ...long) < 400);
  await shot("05-notebook-text.png");
};

steps.change = async () => {
  console.log("\n▶ change one line, restart the plugin");
  await page.click(".workspace-leaf.mod-active .ink-bookmark-ink", { timeout: 5000 });
  await show("ink-notebook", state.drawing);
  await idle();
  const before = (await stats()).lines;
  await addInk(5, lineInk("One more line for the last page.", 170 + 9 * PITCH, 77));
  await idle();
  const again1 = (await stats()).lines - before;
  check(`only what changed is read, not the notebook (${again1} of 57 lines)`, again1 >= 1 && again1 <= 2);
  const ms = await flip(state.text);
  const md = await ev((p) => __t.read(p), state.text);
  check(`the text page has it, after ${ms} ms`, /One more line for the last page/.test(md) && ms < 1500);
  await ev(async () => {
    await app.plugins.disablePlugin("ink-notebook");
    await app.plugins.enablePlugin("ink-notebook");
    await __t.sleep(1500);
  });
  const again = await ev(async (d) => {
    const p = __t.plugin();
    p.sync.forget(d);
    const r = await p.sync.syncInkToText(app.vault.getAbstractFileByPath(d), { network: true });
    return { pending: r.pending, lines: p.localOcr.stats.lines, installed: p.localOcr.installed };
  }, state.drawing);
  check("after a restart nothing has to be read again", again.installed && again.pending === 0 && again.lines === 0, JSON.stringify(again));
};

steps.drawing = async () => {
  console.log("\n▶ writing and a drawing on one page");
  await ev(() => app.commands.executeCommandById("ink-notebook:new-page"));
  await ev((d) => __t.waitFor(() => !!__t.shows("ink-notebook") && __t.view().file.path !== d, 10000, "new page"), state.drawing);
  const { drawing, text } = await ev(() => ({ drawing: __t.view().file.path, text: __t.plugin().pairs.textFor(__t.view().file).path }));
  const loop = (cx, cy, rx, ry, from = 0, to = 6.4) => {
    const pts = [];
    for (let a = from; a <= to; a += 0.08) pts.push(cx + rx * Math.cos(a) + 1.5 * Math.sin(3 * a), cy + ry * Math.sin(a) + 1.5 * Math.cos(2 * a), 0.5);
    return pts;
  };
  const line = (x1, y1, x2, y2) => Array.from({ length: 30 }, (_, i) => [x1 + ((x2 - x1) * i) / 29, y1 + ((y2 - y1) * i) / 29 + Math.sin(i / 3), 0.5]).flat();
  await addInk(0, [
    ...inkOf(["The cell and its parts", "", "A cell has a wall and a center.", "The drawing shows both of them."], 9),
    loop(400, 720, 230, 170),
    loop(400, 720, 70, 60),
    line(440, 690, 760, 600),
    line(600, 820, 760, 880),
  ]);
  await idle();
  await shot("06-drawing-ink.png");
  await flip(text);
  const md = await ev((p) => __t.read(p), text);
  console.log(md.replace(/^/gm, "      "));
  check("the writing is text", accuracy(["The cell and its parts A cell has a wall and a center. The drawing shows both of them."], plain(md)).chars >= 90, md);
  check("the drawing is a picture", (md.match(/```ink-figure/g) ?? []).length === 1, md);
  await sleep(600);
  await shot("07-drawing-text.png");
  // “To text” of the lasso
  await page.click(".workspace-leaf.mod-active .ink-bookmark-ink", { timeout: 5000 });
  await show("ink-notebook", drawing);
  const box = await ev(async () => {
    const s = __t.surface();
    const first = s.page.strokes.filter((x) => x.pts[1] < 200).map((x) => x.id);
    s.selection = { ...s.selection, strokes: new Set(first) };
    await __t.plugin().selectionToText(__t.view());
    return s.page.texts.map((t) => t.text);
  });
  check(`“To text” turns selected writing into a text box: ${box}`, box.length === 1 && distance(box[0], "The cell and its parts") <= 2, String(box));
};

steps.real = async () => {
  if (!process.env.INK_LINES) return;
  console.log("\n▶ a page of real handwriting");
  await ev(() => app.commands.executeCommandById("ink-notebook:new-page"));
  await sleep(1500);
  const text = await ev(() => __t.plugin().pairs.textFor(__t.view().file).path);
  const lines = JSON.parse(fs.readFileSync(process.env.INK_LINES, "utf8"));
  const ink = lines.flatMap((l, i) => {
    const pts = l.strokes.flat();
    const x0 = Math.min(...pts.map((p) => p[0]));
    const ys = pts.map((p) => p[1]).sort((a, b) => a - b);
    const mid = ys[ys.length >> 1];
    const k = Math.min(840 / (Math.max(...pts.map((p) => p[0])) - x0), 26 / (ys[Math.floor(0.9 * ys.length)] - ys[Math.floor(0.1 * ys.length)]));
    return l.strokes.map((s) => s.flatMap(([x, y]) => [80 + (x - x0) * k, 160 + i * PITCH + (y - mid) * k, 0.5]));
  });
  await addInk(0, ink);
  await idle();
  await shot("08-real-ink.png");
  await flip(text);
  const md = await ev((p) => __t.read(p), text);
  console.log(md.replace(/^/gm, "      "));
  const a = accuracy(lines.map((l) => l.text), plain(md));
  check(`real handwriting: ${a.chars}% of the characters, ${a.words}% of the words`, a.chars >= 80);
  await sleep(500);
  await shot("09-real-text.png");
};

steps.offline = async () => {
  console.log("\n▶ nothing left the device");
  const requests = await ev(() => window.__requests.filter((u) => !u.startsWith("http://127.0.0.1:9222")));
  check("no request was made since the model is there", requests.length === 0, [...new Set(requests)].join("\n"));
};

let only = process.argv[2];
for (const name of only ? ["setup", "download", ...only.split(",")] : Object.keys(steps)) {
  if (only === "none") break; // nothing to test without the model
  try {
    await steps[name]();
  } catch (e) {
    failures++;
    if (name === "download") only = "none";
    console.log(`  ✗ step ${name} threw: ${e.stack ?? e}`);
    await shot(`error-${name}.png`).catch(() => {});
  }
}
const unexpected = errors.filter((e) => !/ResizeObserver loop|net::ERR|Failed to load resource/.test(e));
check("no errors in the console", unexpected.length === 0, unexpected.slice(0, 10).join("\n"));
console.log(failures === 0 ? "\nall passed" : `\n${failures} failed`);
if (packServer.listening) packServer.close();
await browser.close();
process.exit(failures === 0 ? 0 : 1);
