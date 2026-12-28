import { requestUrl, type DataAdapter } from "obsidian";
import workerSource from "worker:handwriting";
import { PACK_FILE, PACK_SHA256, PACK_URLS } from "../core/handwriting/pack";
import type { FromWorker, LineWord, ToWorker } from "../core/handwriting/protocol";

/**
 * Handwriting recognition on this device: keeps the model (downloaded once,
 * see core/handwriting/pack.ts) and runs it in background workers. Nothing
 * written is ever sent anywhere.
 */

/** The workers hold about 150 MB each: they are stopped when nothing was written for a while. */
const IDLE_MS = 3 * 60 * 1000;

interface Job {
  id: number;
  strokes: Float32Array[];
  minHeight: number;
  resolve: (words: LineWord[]) => void;
  reject: (e: Error) => void;
}

interface Runner {
  worker: Worker;
  ready: boolean;
  job: Job | null;
}

async function sha256(data: ArrayBuffer): Promise<string> {
  const d = await crypto.subtle.digest("SHA-256", data);
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** Two lines at a time where there are cores (and memory) to spare. */
export function workerCount(cores: number, memoryGb: number | undefined): number {
  return cores >= 6 && (memoryGb === undefined || memoryGb >= 4) ? 2 : 1;
}

export class LocalRecognizer {
  /** The model is on this device. */
  installed = false;
  onChange: () => void = () => {};
  /** Lines read since Obsidian started, and the time they took (shown in the settings). */
  readonly stats = { lines: 0, ms: 0 };
  /** Where the model comes from (tests use a local server). */
  urls: readonly string[] = PACK_URLS;

  private runners: Runner[] = [];
  private jobs: Job[] = [];
  private nextId = 1;
  private starting: Promise<void> | null = null;
  private idleTimer = 0;
  private downloading: Promise<void> | null = null;
  private generation = 0;

  constructor(
    private adapter: DataAdapter,
    private dir: string,
    private languages: () => string[],
  ) {}

  private get path(): string {
    return `${this.dir}/${PACK_FILE}`;
  }

  /** Is the model on this device? (Settings can be synced to a device without it.) */
  async check(): Promise<boolean> {
    this.installed = await this.adapter.exists(this.path);
    this.onChange();
    return this.installed;
  }

  get isDownloading(): boolean {
    return this.downloading !== null;
  }

  download(): Promise<void> {
    this.downloading ??= this.fetchPack().finally(() => {
      this.downloading = null;
      this.onChange();
    });
    return this.downloading;
  }

  private async fetchPack(): Promise<void> {
    let error = "No internet connection";
    for (const url of this.urls) {
      try {
        const res = await requestUrl({ url, throw: false });
        if (res.status !== 200) {
          error = `The server answered ${res.status}`;
          continue;
        }
        const data = res.arrayBuffer;
        if ((await sha256(data)) !== PACK_SHA256) {
          error = "The download is damaged or was changed";
          continue;
        }
        await this.adapter.writeBinary(this.path, data);
        this.installed = true;
        return;
      } catch (e) {
        error = e instanceof Error ? e.message : String(e);
      }
    }
    throw new Error(`The handwriting model could not be downloaded: ${error}`);
  }

  async remove(): Promise<void> {
    this.stop();
    if (await this.adapter.exists(this.path)) await this.adapter.remove(this.path);
    this.installed = false;
    this.onChange();
  }

  /** Read one line (strokes: [x, y, x, y, …] each). */
  recognize(strokes: Float32Array[], minHeight: number): Promise<LineWord[]> {
    return new Promise((resolve, reject) => {
      this.jobs.push({ id: this.nextId++, strokes, minHeight, resolve, reject });
      this.start().then(
        () => this.next(),
        (e: Error) => this.failAll(e),
      );
    });
  }

  private start(): Promise<void> {
    this.touch();
    this.starting ??= this.startWorkers().catch((e: Error) => {
      this.stop();
      throw e;
    });
    return this.starting;
  }

  private async startWorkers(): Promise<void> {
    const generation = this.generation;
    if (!(await this.adapter.exists(this.path))) {
      this.installed = false;
      this.onChange();
      throw new Error("The handwriting model is not on this device (Settings → Ink Notebook → Handwriting recognition)");
    }
    const pack = await this.adapter.readBinary(this.path);
    if (generation !== this.generation) throw new Error("On-device recognition was stopped");
    const nav = navigator as Navigator & { deviceMemory?: number };
    const count = workerCount(nav.hardwareConcurrency ?? 1, nav.deviceMemory);
    const url = URL.createObjectURL(new Blob([workerSource], { type: "text/javascript" }));
    try {
      // the first one is enough to begin with; the others join when they are ready
      await Promise.any(Array.from({ length: count }, () => this.startWorker(url, pack.slice(0))));
    } catch (e) {
      throw e instanceof AggregateError ? (e.errors[0] as Error) : e;
    } finally {
      window.setTimeout(() => URL.revokeObjectURL(url), 10000);
    }
  }

  private startWorker(url: string, pack: ArrayBuffer): Promise<void> {
    return new Promise((resolve, reject) => {
      const worker = new Worker(url);
      const runner: Runner = { worker, ready: false, job: null };
      this.runners.push(runner);
      const fail = (message: string) => {
        worker.terminate();
        this.runners = this.runners.filter((r) => r !== runner);
        const job = runner.job;
        runner.job = null;
        job?.reject(new Error(message));
        reject(new Error(message));
        // the last one is gone: start again with the next line
        if (this.runners.length === 0 && runner.ready) {
          this.starting = null;
          this.failAll(new Error(message));
        }
      };
      worker.onerror = (e) => fail(e.message || "The recognition worker stopped");
      worker.onmessage = (event: MessageEvent<FromWorker>) => {
        const m = event.data;
        if (m.type === "ready") {
          runner.ready = true;
          resolve();
          this.next();
          return;
        }
        if (m.type === "failed") {
          fail(m.message);
          return;
        }
        const job = runner.job;
        runner.job = null;
        if (job && job.id === m.id) {
          if (m.type === "result") {
            this.stats.lines++;
            this.stats.ms += m.ms;
            job.resolve(m.words);
          } else job.reject(new Error(m.message));
        }
        this.next();
      };
      const init: ToWorker = { type: "init", pack, languages: this.languages() };
      worker.postMessage(init, [pack]);
    });
  }

  private next(): void {
    this.touch();
    for (const r of this.runners) {
      if (!r.ready || r.job) continue;
      const job = this.jobs.shift();
      if (!job) return;
      r.job = job;
      const m: ToWorker = { type: "line", id: job.id, strokes: job.strokes, minHeight: job.minHeight };
      r.worker.postMessage(
        m,
        job.strokes.map((s) => s.buffer as ArrayBuffer),
      );
    }
  }

  private failAll(e: Error): void {
    for (const j of this.jobs.splice(0)) j.reject(e);
  }

  private touch(): void {
    window.clearTimeout(this.idleTimer);
    this.idleTimer = window.setTimeout(() => {
      if (this.jobs.length > 0 || this.runners.some((r) => r.job)) this.touch();
      else this.stop();
    }, IDLE_MS);
  }

  /** Stop the workers (they start again when needed, e.g. with other languages). */
  stop(): void {
    this.generation++;
    window.clearTimeout(this.idleTimer);
    const stopped = new Error("On-device recognition was stopped");
    for (const r of this.runners.splice(0)) {
      r.worker.terminate();
      r.job?.reject(stopped);
    }
    this.failAll(stopped);
    this.starting = null;
  }
}
