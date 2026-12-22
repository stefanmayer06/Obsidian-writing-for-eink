import { median, type Pt } from "../geometry";

/**
 * Finds the lines of handwriting among pen strokes.
 *
 * On-device recognition reads one line at a time. Pen strokes make the lines
 * easier to find than pixels do: they come in the order they were written, so
 * strokes are first gathered into runs in writing order, then runs on the same
 * line are joined, and dots, dashes and accents go to the line they belong to.
 */

interface Item {
  index: number;
  x0: number;
  x1: number;
  y0: number;
  y1: number;
  /** Middle of the body of the stroke (without the tips of its loops). */
  cy: number;
}

interface Run {
  items: Item[];
  x0: number;
  x1: number;
}

export interface InkTextLine {
  /** Indices of the strokes, in the order given. */
  strokes: number[];
  /** Slope of the line (dy/dx); 0 for short lines. */
  slope: number;
}

function toItem(points: ReadonlyArray<Pt>, index: number): Item {
  let x0 = Infinity;
  let x1 = -Infinity;
  let y0 = Infinity;
  let y1 = -Infinity;
  for (const p of points) {
    if (p.x < x0) x0 = p.x;
    if (p.x > x1) x1 = p.x;
    if (p.y < y0) y0 = p.y;
    if (p.y > y1) y1 = p.y;
  }
  // middle of the central 70% of the ink, by length: a long tail or loop does not pull it away
  const parts: { y: number; len: number }[] = [];
  let total = 0;
  for (let i = 1; i < points.length; i++) {
    const len = Math.hypot(points[i].x - points[i - 1].x, points[i].y - points[i - 1].y);
    parts.push({ y: (points[i].y + points[i - 1].y) / 2, len });
    total += len;
  }
  let cy = (y0 + y1) / 2;
  if (total > 0) {
    parts.sort((a, b) => a.y - b.y);
    let sum = 0;
    let lo = parts[0].y;
    let hi = parts[parts.length - 1].y;
    let haveLo = false;
    for (const p of parts) {
      sum += p.len;
      if (!haveLo && sum >= 0.15 * total) {
        lo = p.y;
        haveLo = true;
      }
      if (sum >= 0.85 * total) {
        hi = p.y;
        break;
      }
    }
    cy = (lo + hi) / 2;
  }
  return { index, x0, x1, y0, y1, cy };
}

const midX = (i: Item) => (i.x0 + i.x1) / 2;

/** The line through the middles of the items: y = at(x). Short runs are taken as level. */
function fit(items: ReadonlyArray<Item>, size: number): { at: (x: number) => number; slope: number } {
  let sw = 0;
  let sx = 0;
  let sy = 0;
  for (const i of items) {
    const w = Math.max(i.x1 - i.x0, 0.3 * size);
    sw += w;
    sx += w * midX(i);
    sy += w * i.cy;
  }
  const mx = sx / sw;
  const my = sy / sw;
  let sxx = 0;
  let sxy = 0;
  let x0 = Infinity;
  let x1 = -Infinity;
  for (const i of items) {
    const w = Math.max(i.x1 - i.x0, 0.3 * size);
    sxx += w * (midX(i) - mx) ** 2;
    sxy += w * (midX(i) - mx) * (i.cy - my);
    x0 = Math.min(x0, i.x0);
    x1 = Math.max(x1, i.x1);
  }
  // the fewer letters, the less their ups and downs say about the slope
  const slope = x1 - x0 < 5 * size || items.length < 3 || sxx === 0 ? 0 : Math.max(-0.3, Math.min(0.3, sxy / sxx));
  return { at: (x) => my + slope * (x - mx), slope };
}

function addTo(run: Run, item: Item): void {
  run.items.push(item);
  run.x0 = Math.min(run.x0, item.x0);
  run.x1 = Math.max(run.x1, item.x1);
}

/** Vertical distance of an item from the end of a run next to it (its nearest strokes, so slopes are followed). */
function offsetFrom(run: Run, item: Item, size: number): number {
  const near = [...run.items].sort((a, b) => Math.abs(midX(a) - midX(item)) - Math.abs(midX(b) - midX(item))).slice(0, 6);
  return item.cy - fit(near, size).at(midX(item));
}

/** How far (in letter heights) strokes next to each other on a line can be off its middle, and strokes above each other. */
const BESIDE = 1.5;
const ABOVE = 0.7;
/** The same for runs of strokes, whose middle is known better. */
const BESIDE_RUNS = 1.3;
/** Widest gap between the words of a line, in letter heights. */
const WORD_GAP = 5;

const gapBetween = (a: { x0: number; x1: number }, b: { x0: number; x1: number }) => Math.max(a.x0, b.x0) - Math.min(a.x1, b.x1);

/** Vertical distance between two runs where they meet. */
function runDistance(a: Run, b: Run, size: number): number {
  const [s, l] = a.items.length <= b.items.length ? [a, b] : [b, a];
  const side = [...s.items].sort((p, q) => gapBetween(p, l) - gapBetween(q, l)).slice(0, 6);
  return Math.abs(median(side.map((i) => offsetFrom(l, i, size))));
}

function linesOf(items: Item[], size: number): Run[] {
  // 1. runs in writing order
  const runs: Run[] = [];
  let run: Run | null = null;
  for (const item of items) {
    if (run) {
      const gap = gapBetween(run, item);
      // the pen went back to the left: a correction on this line – or the next line
      const back = run.x1 - midX(item) > 3 * size;
      if (gap <= WORD_GAP * size && Math.abs(offsetFrom(run, item, size)) <= (back ? ABOVE : BESIDE) * size) {
        addTo(run, item);
        continue;
      }
    }
    run = { items: [item], x0: item.x0, x1: item.x1 };
    runs.push(run);
  }
  // 2. join runs on the same line (words added later, corrections), the closest first
  for (;;) {
    let best: [number, number] | null = null;
    let bestCost = 1;
    for (let i = 0; i < runs.length; i++) {
      for (let j = i + 1; j < runs.length; j++) {
        const gap = gapBetween(runs[i], runs[j]);
        if (gap > WORD_GAP * size) continue;
        const narrower = Math.min(runs[i].x1 - runs[i].x0, runs[j].x1 - runs[j].x0);
        const limit = -gap > Math.max(0.3 * narrower, 1.5 * size) ? ABOVE : BESIDE_RUNS;
        const d = runDistance(runs[i], runs[j], size) / (limit * size);
        const cost = d + 0.1 * Math.max(0, gap / size);
        if (d <= 1 && cost < bestCost) {
          best = [i, j];
          bestCost = cost;
        }
      }
    }
    if (!best) return runs;
    const [i, j] = best;
    for (const it of runs[j].items) addTo(runs[i], it);
    runs.splice(j, 1);
  }
}

/**
 * The lines of writing among the strokes (each a list of points), top to
 * bottom. Strokes that cannot be writing (much bigger than the rest, stray
 * dots) are in no line. `size` is the usual height of a letter's stroke.
 */
export function segmentLines(strokes: ReadonlyArray<ReadonlyArray<Pt>>): { lines: InkTextLine[]; size: number } {
  const all = strokes.map((s, i) => toItem(s, i)).filter((i) => Number.isFinite(i.x0));
  if (all.length === 0) return { lines: [], size: 0 };
  const extent = (i: Item) => Math.max(i.x1 - i.x0, i.y1 - i.y0);
  const rough = median(all.map(extent));
  const tall = all.filter((i) => extent(i) >= 0.4 * rough && i.y1 - i.y0 >= 0.25 * rough);
  // the size of the writing: the usual height of a stroke that is not a dot or a dash
  const size = Math.max(4, median((tall.length > 0 ? tall : all).map((i) => i.y1 - i.y0)));

  const marks: Item[] = [];
  const body: Item[] = [];
  const big: Item[] = [];
  for (const i of all) {
    const h = i.y1 - i.y0;
    if (h > 3.6 * size) big.push(i);
    else if (extent(i) < 0.45 * size || h < 0.28 * size) marks.push(i);
    else body.push(i);
  }
  const lines = linesOf(body, size);

  // a tall stroke that fits a line is part of it: "ly" in one go among small letters
  for (const b of [...big]) {
    if (b.x1 - b.x0 > 4 * size) continue;
    const home = lines.find((l) => {
      const height = Math.max(...l.items.map((i) => i.y1)) - Math.min(...l.items.map((i) => i.y0));
      return l.items.length > 2 && gapBetween(l, b) <= 2 * size && b.y1 - b.y0 <= 1.7 * height && Math.abs(offsetFrom(l, b, size)) <= BESIDE * size;
    });
    if (!home) continue;
    addTo(home, b);
    big.splice(big.indexOf(b), 1);
  }

  // 3. dots, dashes, crossings and accents
  const lineOfStroke = new Map<number, Run>();
  for (const l of lines) for (const i of l.items) lineOfStroke.set(i.index, l);
  const bodyOrder = body.map((i) => i.index);
  const attach: [Run, Item][] = [];
  for (const m of marks) {
    // the strokes written just before and after a mark are usually on its line
    let k = 0;
    while (k < bodyOrder.length && bodyOrder[k] < m.index) k++;
    const beside = [bodyOrder[k - 1], bodyOrder[k]].map((i) => (i === undefined ? undefined : lineOfStroke.get(i)));
    let best: Run | null = null;
    let bestCost = 1.6;
    for (const l of lines) {
      const dx = Math.max(0, gapBetween(l, m));
      if (dx > 3 * size) continue;
      const dy = offsetFrom(l, m, size);
      const cost = (dy < 0 ? -dy / (1.25 * size) : dy / (0.95 * size)) + dx / (3 * size) - (beside.includes(l) ? 0.35 : 0);
      if (cost < bestCost) {
        best = l;
        bestCost = cost;
      }
    }
    if (best) attach.push([best, m]);
  }
  const out = lines.map((l) => ({ run: l, slope: fit(l.items, size).slope, top: median(l.items.map((i) => i.cy)) }));
  for (const [l, m] of attach) addTo(l, m);

  const result = out.sort((a, b) => a.top - b.top).map(({ run: r, slope }) => ({ strokes: r.items.map((i) => i.index).sort((a, b) => a - b), slope }));
  // writing much bigger than the rest (a heading): on its own
  if (big.length > 1 && big.length < all.length) {
    for (const l of segmentLines(big.map((i) => strokes[i.index])).lines) result.push({ strokes: l.strokes.map((k) => big[k].index), slope: l.slope });
  }
  return { lines: result, size };
}
