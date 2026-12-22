/** Messages between the plugin and its recognition workers. */

export interface WorkerInit {
  type: "init";
  /** The pack as downloaded (gzip). */
  pack: ArrayBuffer;
  languages: string[];
}

export interface WorkerLine {
  type: "line";
  id: number;
  /** Per stroke [x, y, x, y, …], level (the slope of the line is taken out). */
  strokes: Float32Array[];
  minHeight: number;
}

export type ToWorker = WorkerInit | WorkerLine;

export interface LineWord {
  text: string;
  confidence: number;
  /** Read clearly, and in the word list. */
  known: boolean;
  /** Where the word is, in the x of the strokes sent. */
  x0: number;
  x1: number;
}

export type FromWorker =
  | { type: "ready" }
  | { type: "failed"; message: string }
  | { type: "result"; id: number; words: LineWord[]; ms: number }
  | { type: "error"; id: number; message: string };
