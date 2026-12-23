import { gunzipSync } from "node:zlib";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import type { Pt } from "../src/core/geometry";
import { decodeLine, Lexicon } from "../src/core/handwriting/ctc";
import { lineFromWords, moveLine, pageSignature, planLines, strokesByPage } from "../src/core/handwriting/lines";
import { lexiconLanguages, PACK_BYTES, PACK_FILE, PACK_LANGUAGES, PACK_SHA256, PACK_URLS, readPack } from "../src/core/handwriting/pack";
import { LINE_HEIGHT, rasterizeLine } from "../src/core/handwriting/raster";
import { segmentLines } from "../src/core/handwriting/segment";
import { stroke } from "./helpers";

/** A letter-like zigzag of the given size. */
function letter(x: number, y: number, w = 14, h = 20): Pt[] {
  return Array.from({ length: 13 }, (_, i) => ({ x: x + (w * i) / 12, y: y + (i % 2 === 0 ? 0 : h) }));
}

/** Letters in a row; `slope` lets the line climb or fall. */
function row(x: number, y: number, count: number, slope = 0): Pt[][] {
  return Array.from({ length: count }, (_, i) => letter(x + i * 20, y + i * 20 * slope));
}

const sorted = (a: ReadonlyArray<ReadonlyArray<number>>) => a.map((l) => [...l].sort((p, q) => p - q));
const range = (from: number, to: number) => Array.from({ length: to - from }, (_, i) => from + i);

describe("finding the lines of handwriting", () => {
  it("finds lines from top to bottom", () => {
    const { lines, size } = segmentLines([...row(0, 0, 12), ...row(0, 60, 10), ...row(0, 120, 8)]);
    expect(lines.map((l) => l.strokes)).toEqual([range(0, 12), range(12, 22), range(22, 30)]);
    expect(size).toBeCloseTo(20);
  });

  it("keeps sloping lines apart", () => {
    const { lines } = segmentLines([...row(0, 0, 25, 0.12), ...row(0, 45, 25, 0.12)]);
    expect(lines.map((l) => l.strokes)).toEqual([range(0, 25), range(25, 50)]);
    expect(lines[0].slope).toBeCloseTo(0.12, 1);
  });

  it("adds a word written later to its line", () => {
    const { lines } = segmentLines([...row(0, 0, 6), ...row(0, 60, 12), ...row(150, 0, 5)]);
    expect(sorted(lines.map((l) => l.strokes))).toEqual([[...range(0, 6), ...range(18, 23)], range(6, 18)]);
  });

  it("puts dots and dashes on the line they belong to", () => {
    const dot: Pt[] = [
      { x: 45, y: 52 },
      { x: 46, y: 53 },
    ];
    const { lines } = segmentLines([...row(0, 0, 10), ...row(0, 60, 10), dot]);
    expect(sorted(lines.map((l) => l.strokes))).toEqual([range(0, 10), range(10, 21)]);
  });

  it("keeps a tall stroke among small letters", () => {
    // "l" has an ascender; "ly" written in one go is higher still
    const ascender = letter(200, -20, 8, 45);
    const tall = letter(222, -20, 20, 75);
    const { lines } = segmentLines([...row(0, 0, 10), ascender, tall, ...row(0, 90, 10)]);
    expect(lines[0].strokes).toEqual(range(0, 12));
  });

  it("has no lines without strokes", () => {
    expect(segmentLines([])).toEqual({ lines: [], size: 0 });
  });
});

describe("drawing a line for the model", () => {
  it("is as high as the model reads, dark on white", () => {
    const img = rasterizeLine([[0, 0, 100, 20]]);
    expect(img.height).toBe(LINE_HEIGHT);
    expect(img.data.length).toBe(img.width * img.height);
    expect(Math.min(...img.data)).toBeLessThan(0.1);
    expect(img.data[img.width - 1]).toBe(1);
  });

  it("does not blow up a lone dash", () => {
    const rows = (img: ReturnType<typeof rasterizeLine>) => range(0, img.height).filter((r) => img.data.slice(r * img.width, (r + 1) * img.width).some((v) => v < 0.5)).length;
    expect(rows(rasterizeLine([[0, 0, 10, 4]], 30))).toBeLessThan(12);
    expect(rows(rasterizeLine([[0, 0, 10, 4]]))).toBeGreaterThan(30);
  });

  it("maps image positions back to the line", () => {
    const img = rasterizeLine([[50, 0, 150, 20]]);
    expect(50 * img.scaleX + img.offsetX).toBeCloseTo(6);
    expect((img.width - 6 - img.offsetX) / img.scaleX).toBeCloseTo(150, 0);
  });

  it("draws something empty for no ink", () => {
    expect(Math.min(...rasterizeLine([]).data)).toBe(1);
  });
});

describe("turning the model's output into text", () => {
  const chars = ["", ..." abcdefghijklmnopqrstuvwxyzHW'-".split("")];
  /** One step per entry: characters with their probabilities; the rest is "none". */
  const output = (steps: Record<string, number>[]) => {
    const p = new Float32Array(steps.length * chars.length);
    steps.forEach((s, t) => {
      let rest = 1;
      for (const [c, v] of Object.entries(s)) {
        p[t * chars.length + chars.indexOf(c)] = v;
        rest -= v;
      }
      p[t * chars.length] = Math.max(0, rest);
    });
    return p;
  };
  const read = (steps: Record<string, number>[], lex: Lexicon | null = null) => decodeLine(output(steps), steps.length, chars, lex);
  const sure = (text: string) => [...text].flatMap((c) => [{ [c]: 0.98 }, {}]);

  it("joins repeated steps and keeps double letters", () => {
    expect(read([{ h: 0.9 }, { h: 0.9 }, { e: 0.9 }, { l: 0.9 }, {}, { l: 0.9 }, { o: 0.9 }]).text).toBe("hello");
  });

  it("prefers words of the language where the ink is unclear", () => {
    const lex = new Lexicon(["the 1000\nupstairs 20\ngo 300"]);
    const unclear = [{ u: 0.45, v: 0.5 }, {}, ...sure("pstairs")];
    expect(read(unclear).text).toBe("vpstairs");
    expect(read(unclear, lex).text).toBe("upstairs");
  });

  it("leaves clearly written names alone", () => {
    const lex = new Lexicon(["the 1000\nboot 20"]);
    expect(read(sure("boox"), lex).text).toBe("boox");
  });

  it("gives the words with their place, and whether they are known", () => {
    const line = read(sure("the qzx"), new Lexicon(["the 1000"]));
    expect(line.words.map((w) => [w.text, w.known])).toEqual([
      ["the", true],
      ["qzx", false],
    ]);
    expect(line.words[0].start).toBe(0);
    expect(line.words[0].end).toBeLessThan(line.words[1].start);
    expect(line.words[0].confidence).toBeGreaterThan(0.9);
  });

  it("reads nothing from an empty line", () => {
    expect(read([{}, {}, {}])).toEqual({ text: "", words: [] });
  });
});

describe("lines of a page", () => {
  const page = { x: 0, y: 0, w: 1000, h: 1400 };
  const writing = (y: number, dx = 0) => range(0, 8).map((i) => stroke(`s${y}-${i}`, 100 + dx + i * 20, y, 14, 20));

  it("names a line by its ink, not by its place or the strokes' ids", () => {
    const [a] = planLines(writing(100), page);
    const [b] = planLines(writing(500, 37), page);
    expect(b.key).toBe(a.key);
    expect(b.origin).toEqual({ x: a.origin.x + 37, y: a.origin.y + 400 });
  });

  it("gives a page the same signature wherever it is in the notebook, until a stroke changes", () => {
    const a = pageSignature(writing(100), page);
    const moved = writing(100).map((s) => ({ ...s, y: s.y + 3000 }));
    expect(pageSignature(moved, { x: 0, y: 3000 })).toBe(a);
    expect(pageSignature(writing(100).slice(1), page)).not.toBe(a);
    expect(pageSignature([...writing(100).slice(1), stroke("s100-0", 101, 100, 14, 20)], page)).not.toBe(a);
  });

  it("gives changed ink another name, and only that line", () => {
    const before = planLines([...writing(100), ...writing(200)], page);
    const after = planLines([...writing(100), ...writing(200), stroke("new", 262, 200, 14, 20)], page);
    expect(after).toHaveLength(2);
    expect(after[0].key).toBe(before[0].key);
    expect(after[1].key).not.toBe(before[1].key);
  });

  it("keeps the strokes of different pages apart", () => {
    const right = { x: 1000, y: 0, w: 1000, h: 1400 };
    // begun beside the page, most of it on the page
    const early = stroke("early", 1995, 700, -300, 20);
    const groups = strokesByPage([...writing(100, 1000).map((s) => ({ ...s, id: `r${s.id}` })), ...writing(100), { ...early, x: 2005 }], [page, right]);
    expect(groups.map((g) => [g.at.x, g.strokes.length])).toEqual([
      [0, 8],
      [1000, 9],
    ]);
    const [a, b] = groups.map((g) => planLines(g.strokes.slice(0, 8), g.at)[0]);
    expect(b.key).toBe(a.key);
    expect(b.origin).toEqual(a.origin);
  });

  it("gives every word the box of its ink and moves lines", () => {
    const ink = [Float32Array.of(0, 0, 40, 20), Float32Array.of(80, 5, 120, 25)];
    const line = lineFromWords(ink, [
      { text: "one", confidence: 0.9, known: true, x0: 2, x1: 38 },
      { text: "two", confidence: 0.8, known: false, x0: 82, x1: 118 },
    ]);
    expect(line?.text).toBe("one two");
    expect(line?.words.map((w) => w.box)).toEqual([
      { x: 0, y: 0, w: 40, h: 20 },
      { x: 80, y: 5, w: 40, h: 20 },
    ]);
    expect(line?.words[0].known).toBe(true);
    const moved = moveLine(line!, { x: 10, y: 100 });
    expect(moved.box).toEqual({ x: 10, y: 100, w: 120, h: 25 });
    expect(moved.words[1].box.x).toBe(90);
    expect(line?.box.x).toBe(0);
    expect(lineFromWords(ink, [])).toBeNull();
  });
});

describe("the handwriting model", () => {
  const file = readFileSync(new URL(`../models/${PACK_FILE}`, import.meta.url));

  it("is the file the plugin accepts", () => {
    expect(file.length).toBe(PACK_BYTES);
    expect(createHash("sha256").update(file).digest("hex")).toBe(PACK_SHA256);
    for (const url of PACK_URLS) expect(url).toMatch(new RegExp(`^https://raw\\.githubusercontent\\.com/.+/models/${PACK_FILE.replace(".", "\\.")}$`));
  });

  it("has everything recognition needs", () => {
    const raw = gunzipSync(file);
    const pack = readPack(raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.length) as ArrayBuffer);
    expect(pack.chars[0]).toBe("");
    for (const c of "aZ09äöüßéñ .,-[]") expect(pack.chars).toContain(c);
    expect([...pack.file("ort.wasm").subarray(0, 4)]).toEqual([0, 0x61, 0x73, 0x6d]);
    expect(pack.file("model.onnx").length).toBeGreaterThan(1e6);
    for (const l of Object.keys(PACK_LANGUAGES)) expect(new Lexicon([new TextDecoder().decode(pack.file(`words/${l}`))]).size).toBeGreaterThan(20000);
    expect(() => pack.file("nothing")).toThrow();
  });

  it("refuses other files", () => {
    expect(() => readPack(new ArrayBuffer(64))).toThrow("not a handwriting model");
  });

  it("uses the word lists of the chosen language, or Obsidian's and English", () => {
    expect(lexiconLanguages("de", "en")).toEqual(["de"]);
    expect(lexiconLanguages("auto", "de")).toEqual(["de", "en"]);
    expect(lexiconLanguages("auto", "pt-BR")).toEqual(["pt", "en"]);
    expect(lexiconLanguages("auto", "en-GB")).toEqual(["en"]);
    expect(lexiconLanguages("auto", "ja")).toEqual(["en"]);
  });
});
