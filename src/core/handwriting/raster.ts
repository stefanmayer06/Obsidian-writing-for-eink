/**
 * Draws a line of handwriting as the image the recognition model reads:
 * dark ink on white, 48 pixels high, as wide as the line needs.
 */

export const LINE_HEIGHT = 48;
const PAD_X = 6;
const PAD_Y = 3;
/** Half the width of the pen in the image. */
const PEN = 1.2;
/**
 * The model reads one letter per 8 pixels at most. Handwriting is narrower than
 * the print it also knows: drawn wider, it makes a third fewer mistakes.
 */
export const STRETCH = 1.35;
const MAX_WIDTH = 3200;

export interface LineImage {
  width: number;
  height: number;
  /** 1 = paper, 0 = ink; row by row. */
  data: Float32Array;
  /** Image x of a position in the line's coordinates, and back. */
  scaleX: number;
  offsetX: number;
}

/**
 * strokes: flat [x, y, x, y, …] per stroke.
 * minHeight: writing lower than this (a lone dash or "o") is not blown up to the full height.
 */
export function rasterizeLine(strokes: ReadonlyArray<ArrayLike<number>>, minHeight = 0): LineImage {
  let x0 = Infinity;
  let x1 = -Infinity;
  let y0 = Infinity;
  let y1 = -Infinity;
  for (const s of strokes) {
    for (let i = 0; i + 1 < s.length; i += 2) {
      x0 = Math.min(x0, s[i]);
      x1 = Math.max(x1, s[i]);
      y0 = Math.min(y0, s[i + 1]);
      y1 = Math.max(y1, s[i + 1]);
    }
  }
  if (!Number.isFinite(x0)) return { width: 16, height: LINE_HEIGHT, data: new Float32Array(16 * LINE_HEIGHT).fill(1), scaleX: 1, offsetX: 0 };
  const h = Math.max(y1 - y0, minHeight, 1);
  const top = (y0 + y1 - h) / 2;
  const scale = (LINE_HEIGHT - 2 * PAD_Y) / h;
  const scaleX = Math.min(scale * STRETCH, (MAX_WIDTH - 2 * PAD_X) / Math.max(1, x1 - x0));
  const width = Math.max(16, Math.ceil((x1 - x0) * scaleX + 2 * PAD_X));
  const data = new Float32Array(width * LINE_HEIGHT).fill(1);
  const px = (x: number) => (x - x0) * scaleX + PAD_X;
  const py = (y: number) => (y - top) * scale + PAD_Y;
  const reach = PEN + 0.5;
  const segment = (ax: number, ay: number, bx: number, by: number) => {
    const dx = bx - ax;
    const dy = by - ay;
    const len2 = dx * dx + dy * dy;
    const c0 = Math.max(0, Math.floor(Math.min(ax, bx) - reach));
    const c1 = Math.min(width - 1, Math.ceil(Math.max(ax, bx) + reach));
    const r0 = Math.max(0, Math.floor(Math.min(ay, by) - reach));
    const r1 = Math.min(LINE_HEIGHT - 1, Math.ceil(Math.max(ay, by) + reach));
    for (let r = r0; r <= r1; r++) {
      for (let c = c0; c <= c1; c++) {
        // distance of the pixel's middle from the segment
        const qx = c + 0.5 - ax;
        const qy = r + 0.5 - ay;
        const t = len2 > 0 ? Math.max(0, Math.min(1, (qx * dx + qy * dy) / len2)) : 0;
        const v = 1 - Math.max(0, Math.min(1, reach - Math.hypot(qx - t * dx, qy - t * dy)));
        const k = r * width + c;
        if (v < data[k]) data[k] = v;
      }
    }
  };
  for (const s of strokes) {
    if (s.length < 2) continue;
    if (s.length < 4) segment(px(s[0]), py(s[1]), px(s[0]), py(s[1]));
    for (let i = 2; i + 1 < s.length; i += 2) segment(px(s[i - 2]), py(s[i - 1]), px(s[i]), py(s[i + 1]));
  }
  return { width, height: LINE_HEIGHT, data, scaleX, offsetX: PAD_X - x0 * scaleX };
}
