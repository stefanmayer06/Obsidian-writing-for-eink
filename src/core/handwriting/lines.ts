import { absolutePoints, containsPoint, elementRect, unionAll, type Pt, type Rect } from "../geometry";
import { shortHash } from "../hash";
import type { OcrLine, OcrWord } from "../ocrTypes";
import { strokeSignature } from "../rasterPlan";
import type { SceneElement } from "../scene";
import type { LineWord } from "./protocol";
import { segmentLines } from "./segment";

/** A line of handwriting on a page. */
export interface LineRef {
  strokeIds: string[];
  /**
   * Names the line by its ink alone – not by where it is or which strokes it is
   * made of – so a line is read once, however the page around it changes.
   */
  key: string;
  /** Where the line is on its page. */
  origin: Pt;
}

/** The same with its ink, to be read. */
export interface LinePlan extends LineRef {
  /** The ink with the slope of the line taken out, [x, y, …] per stroke, from the line's origin. */
  strokes: Float32Array[];
  minHeight: number;
}

/** Two 32-bit hashes of the ink. Points are taken as the file stores them (tenths of a unit on their page), so saving does not change the key. */
function inkKey(strokes: ReadonlyArray<ReadonlyArray<Pt>>, page: Pt): string {
  let a = 0x811c9dc5;
  let b = 0x9747b28c;
  const add = (n: number) => {
    a = Math.imul(a ^ n, 0x01000193);
    a ^= a >>> 15;
    b = Math.imul(b ^ n, 0x5bd1e995);
    b ^= b >>> 13;
  };
  const x0 = Math.round((strokes[0][0].x - page.x) * 10);
  const y0 = Math.round((strokes[0][0].y - page.y) * 10);
  for (const s of strokes) {
    add(s.length);
    for (const p of s) {
      add(Math.round((p.x - page.x) * 10) - x0);
      add(Math.round((p.y - page.y) * 10) - y0);
    }
  }
  return (a >>> 0).toString(36) + (b >>> 0).toString(36);
}

/** The strokes of every page with writing, and where the page is in the scene. */
export function strokesByPage(strokes: ReadonlyArray<SceneElement>, pages: ReadonlyArray<Rect>): { at: Pt; strokes: SceneElement[] }[] {
  const groups = new Map<number, SceneElement[]>();
  for (const s of strokes) {
    const [x, y] = s.points?.[0] ?? [0, 0];
    let page = pages.findIndex((p) => containsPoint(p, { x: s.x + x, y: s.y + y }));
    if (page < 0) {
      // begun beside the page
      const r = elementRect(s);
      page = pages.findIndex((p) => containsPoint(p, { x: r.x + r.w / 2, y: r.y + r.h / 2 }));
    }
    const g = groups.get(page);
    if (g) g.push(s);
    else groups.set(page, [s]);
  }
  return [...groups].sort((a, b) => a[0] - b[0]).map(([page, g]) => ({ at: pages[page] ?? { x: 0, y: 0 }, strokes: g }));
}

/** Changes when a stroke of the page changes, but not with the place of the page in the scene. */
export function pageSignature(strokes: ReadonlyArray<SceneElement>, at: Pt): string {
  const sig = strokes.map((s) => strokeSignature({ ...s, x: s.x - at.x, y: s.y - at.y })).join("|");
  return shortHash(sig, 8) + shortHash(`${sig}#`, 8);
}

/** The lines of handwriting among the strokes of a page. */
export function planLines(strokes: ReadonlyArray<SceneElement>, at: Pt): LinePlan[] {
  const points = strokes.map((s) => absolutePoints(s));
  const { lines, size } = segmentLines(points);
  return lines.map((line) => {
    const origin = points[line.strokes[0]][0];
    const length = Math.hypot(1, line.slope);
    const cos = 1 / length;
    const sin = line.slope / length;
    const level = line.strokes.map((i) => {
      const flat = new Float32Array(points[i].length * 2);
      points[i].forEach((p, k) => {
        const x = p.x - origin.x;
        const y = p.y - origin.y;
        flat[2 * k] = x * cos + y * sin;
        flat[2 * k + 1] = y * cos - x * sin;
      });
      return flat;
    });
    return {
      strokeIds: line.strokes.map((i) => strokes[i].id),
      key: inkKey(
        line.strokes.map((i) => points[i]),
        at,
      ),
      origin: { x: origin.x - at.x, y: origin.y - at.y },
      strokes: level,
      minHeight: 1.3 * size,
    };
  });
}

/**
 * The words read, with the boxes of their ink (relative to the line's origin).
 * `strokes`: the ink as it was sent (see LinePlan.strokes).
 */
export function lineFromWords(strokes: ReadonlyArray<Float32Array>, words: ReadonlyArray<LineWord>): OcrLine | null {
  if (words.length === 0) return null;
  // the ink between the middles of the gaps before and after a word is the word's
  const cuts = words.slice(1).map((w, i) => (words[i].x1 + w.x0) / 2);
  const boxes = words.map(() => ({ x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity }));
  for (const s of strokes) {
    let k = -1;
    for (let i = 0; i + 1 < s.length; i += 2) {
      if (k < 0 || (k > 0 && s[i] < cuts[k - 1]) || (k < cuts.length && s[i] >= cuts[k])) {
        k = 0;
        while (k < cuts.length && s[i] >= cuts[k]) k++;
      }
      const b = boxes[k];
      if (s[i] < b.x0) b.x0 = s[i];
      if (s[i] > b.x1) b.x1 = s[i];
      if (s[i + 1] < b.y0) b.y0 = s[i + 1];
      if (s[i + 1] > b.y1) b.y1 = s[i + 1];
    }
  }
  const round = (n: number) => Math.round(n * 10) / 10;
  const out: OcrWord[] = [];
  words.forEach((w, i) => {
    const b = boxes[i];
    if (b.x1 < b.x0) return; // no ink of its own
    out.push({ text: w.text, confidence: Math.round(w.confidence * 100) / 100, ...(w.known ? { known: true } : {}), box: { x: round(b.x0), y: round(b.y0), w: round(b.x1 - b.x0), h: round(b.y1 - b.y0) } });
  });
  const box = unionAll(out.map((w) => w.box));
  return box ? { text: out.map((w) => w.text).join(" "), box, words: out } : null;
}

/** A line read before, where it is now. */
export function moveLine(line: OcrLine, by: Pt): OcrLine {
  const move = (r: Rect): Rect => ({ x: r.x + by.x, y: r.y + by.y, w: r.w, h: r.h });
  return { text: line.text, box: move(line.box), words: line.words.map((w) => ({ ...w, box: move(w.box) })) };
}
