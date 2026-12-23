import * as ort from "onnxruntime-web/wasm";
import { decodeLine, Lexicon } from "../core/handwriting/ctc";
import { readPack } from "../core/handwriting/pack";
import type { FromWorker, LineWord, ToWorker, WorkerLine } from "../core/handwriting/protocol";
import { rasterizeLine } from "../core/handwriting/raster";

/**
 * Reads lines of handwriting in the background, so that the pen never waits
 * for it. Bundled into main.js as text (see esbuild.config.mjs) and started
 * from there. It makes no requests: everything it needs is in the pack.
 */

const scope = self as unknown as { postMessage(m: FromWorker): void; onmessage: ((e: MessageEvent<ToWorker>) => void) | null };

interface Engine {
  session: ort.InferenceSession;
  chars: string[];
  lexicon: Lexicon;
}

async function load(pack: ArrayBuffer, languages: string[]): Promise<Engine> {
  const raw = await new Response(new Blob([pack]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
  const files = readPack(raw);
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.proxy = false;
  ort.env.wasm.wasmBinary = files.file("ort.wasm").buffer as ArrayBuffer;
  const session = await ort.InferenceSession.create(files.file("model.onnx"), { executionProviders: ["wasm"], graphOptimizationLevel: "all" });
  const text = new TextDecoder();
  return { session, chars: files.chars, lexicon: new Lexicon(languages.map((l) => text.decode(files.file(`words/${l}`)))) };
}

async function read(e: Engine, line: WorkerLine): Promise<LineWord[]> {
  const image = rasterizeLine(line.strokes, line.minHeight);
  const n = image.width * image.height;
  // three equal colour channels, −1 … 1
  const input = new Float32Array(3 * n);
  for (let i = 0; i < n; i++) input[i] = image.data[i] * 2 - 1;
  input.copyWithin(n, 0, n);
  input.copyWithin(2 * n, 0, n);
  const tensor = new ort.Tensor("float32", input, [1, 3, image.height, image.width]);
  const result = await e.session.run({ [e.session.inputNames[0]]: tensor });
  const out = result[e.session.outputNames[0]];
  const steps = out.dims[1];
  const decoded = decodeLine(out.data as Float32Array, steps, e.chars, e.lexicon);
  const step = image.width / steps;
  const toX = (t: number) => (t * step - image.offsetX) / image.scaleX;
  out.dispose();
  return decoded.words.map((w) => ({ text: w.text, confidence: w.confidence, known: w.known, x0: toX(w.start), x1: toX(w.end + 1) }));
}

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));
let engine: Promise<Engine> | null = null;
/** One line at a time. */
let last: Promise<unknown> = Promise.resolve();

scope.onmessage = (event) => {
  const m = event.data;
  if (m.type === "init") {
    engine = load(m.pack, m.languages);
    engine.then(
      () => scope.postMessage({ type: "ready" }),
      (e) => scope.postMessage({ type: "failed", message: message(e) }),
    );
    return;
  }
  last = last.then(async () => {
    try {
      if (!engine) throw new Error("The handwriting model is not loaded");
      const e = await engine;
      const started = performance.now();
      const words = await read(e, m);
      scope.postMessage({ type: "result", id: m.id, words, ms: performance.now() - started });
    } catch (e) {
      scope.postMessage({ type: "error", id: m.id, message: message(e) });
    }
  });
};
