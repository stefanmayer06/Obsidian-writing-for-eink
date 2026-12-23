import type { DataAdapter } from "obsidian";
import { lineFromWords, moveLine, pageSignature, planLines, strokesByPage, type LinePlan, type LineRef } from "../core/handwriting/lines";
import { elementRect, type Pt } from "../core/geometry";
import { mapOcrResult, type OcrLine } from "../core/ocrTypes";
import { imageRectToScene, planOcrUnits, type OcrUnit } from "../core/rasterPlan";
import { getInkData, type SceneElement } from "../core/scene";
import { AzureHttpError, isApiUnavailable, isOnline, OfflineError, recognize, type ApiVersion } from "./azureClient";
import { renderStrokesPng } from "./rasterizer";
import type { LocalRecognizer } from "./localRecognizer";
import { isAzureConfigured, type InkSettings } from "../settings";

/**
 * Handwriting recognition with caching and rate limiting.
 *
 * Results are cached per "OCR unit" (a cluster of strokes) in scene
 * coordinates; a unit's key changes whenever one of its strokes changes, so
 * editing one corner of a page only re-recognises that corner.
 *
 * On-device recognition reads and caches line by line instead: a line is read
 * once, also when the page around it changes.
 */

export type OcrStatus = "ok" | "offline" | "not-configured" | "error" | "partial";

export interface RecognizeOutcome {
  lines: OcrLine[];
  /** Strokes whose unit could not be recognised (yet). */
  pendingIds: Set<string>;
  status: OcrStatus;
  error?: string;
  /** Number of recognition requests sent. */
  requests: number;
}

interface CacheEntry {
  t: number;
  lines: OcrLine[];
}

const CACHE_LIMIT = 4000;
/** Pages whose lines are remembered. */
const PLAN_LIMIT = 300;
/** Writing further apart than this is recognised separately. */
const UNIT_GAP = 150;

export class OcrService {
  private cache = new Map<string, CacheEntry>();
  private cacheDirty = false;
  private saveTimer: number | null = null;
  private requestTimes: number[] = [];
  private lastError: string | null = null;
  /** Lines being read on this device, by cache key. */
  private reading = new Map<string, Promise<OcrLine[]>>();
  /** The lines of pages, by the pages' signatures. */
  private plans = new Map<string, LineRef[]>();

  constructor(
    private adapter: DataAdapter,
    private cachePath: string,
    private getSettings: () => InkSettings,
    private saveSettings: () => Promise<void>,
    readonly local: LocalRecognizer,
  ) {}

  /** Handwriting is read on this device, not by Azure. */
  get isLocal(): boolean {
    return this.getSettings().recognition === "local";
  }

  /** Recognition is set up: the model is on this device, or there is an Azure key. */
  configured(): boolean {
    return this.isLocal ? this.local.installed : isAzureConfigured(this.getSettings());
  }

  /** Recognition can be used now (Azure needs a connection). */
  available(): boolean {
    return this.isLocal || isOnline();
  }

  get lastErrorMessage(): string | null {
    return this.lastError;
  }

  async loadCache(): Promise<void> {
    try {
      if (!(await this.adapter.exists(this.cachePath))) return;
      const raw = JSON.parse(await this.adapter.read(this.cachePath)) as { v?: number; entries?: Record<string, CacheEntry> };
      if (raw?.v !== 1 || !raw.entries) return;
      for (const [k, v] of Object.entries(raw.entries)) {
        if (v && Array.isArray(v.lines)) this.cache.set(k, v);
      }
    } catch (e) {
      console.warn("Ink Notebook: OCR cache could not be read and will be rebuilt", e);
    }
  }

  private scheduleSave(delayMs = 3000): void {
    this.cacheDirty = true;
    if (this.saveTimer !== null) return;
    this.saveTimer = window.setTimeout(() => {
      this.saveTimer = null;
      void this.flush();
    }, delayMs);
  }

  async flush(): Promise<void> {
    if (!this.cacheDirty) return;
    this.cacheDirty = false;
    // keep the newest entries
    if (this.cache.size > CACHE_LIMIT) {
      const sorted = [...this.cache.entries()].sort((a, b) => b[1].t - a[1].t).slice(0, CACHE_LIMIT);
      this.cache = new Map(sorted);
    }
    try {
      await this.adapter.write(this.cachePath, JSON.stringify({ v: 1, entries: Object.fromEntries(this.cache) }));
    } catch (e) {
      console.warn("Ink Notebook: could not save OCR cache", e);
    }
  }

  clearCache(): void {
    this.cache.clear();
    this.scheduleSave();
  }

  hasCached(unit: OcrUnit): boolean {
    return unit.renderIds.length === 0 || this.cache.has(unit.key);
  }

  private async rateLimit(deadline: number): Promise<boolean> {
    const perMinute = Math.max(1, this.getSettings().requestsPerMinute);
    for (;;) {
      const now = Date.now();
      this.requestTimes = this.requestTimes.filter((t) => now - t < 60000);
      if (this.requestTimes.length < perMinute) {
        this.requestTimes.push(now);
        return true;
      }
      const wait = 60000 - (now - this.requestTimes[0]) + 50;
      if (now + wait > deadline) return false;
      await new Promise((r) => window.setTimeout(r, Math.min(wait, 5000)));
    }
  }

  private apiFor(s: InkSettings): ApiVersion {
    if (s.azureApi === "v4" || s.azureApi === "v3.2") return s.azureApi;
    return s.azureDetectedApi || "v4";
  }

  /** Recognise one image with the user's Azure resource (automatic API detection). */
  private async recognizePng(png: ArrayBuffer): Promise<OcrLine[] | null> {
    const s = this.getSettings();
    const cfg = {
      endpoint: s.azureEndpoint,
      key: s.azureKey,
      api: this.apiFor(s),
      language: s.azureLanguage,
      timeoutMs: s.transcribeTimeoutSec * 1000,
    };
    try {
      return (await recognize(png, cfg)).lines;
    } catch (e) {
      if (s.azureApi === "auto" && isApiUnavailable(e)) {
        const other: ApiVersion = cfg.api === "v4" ? "v3.2" : "v4";
        const lines = (await recognize(png, { ...cfg, api: other })).lines;
        s.azureDetectedApi = other;
        await this.saveSettings();
        return lines;
      }
      throw e;
    }
  }

  /** Read the handwriting among the strokes, on this device or with Azure. */
  recognize(
    strokes: ReadonlyArray<SceneElement>,
    elementsById: ReadonlyMap<string, SceneElement>,
    opts: { network: boolean; deadline: number },
  ): Promise<RecognizeOutcome> {
    return this.isLocal ? this.readPages(strokes, elementsById, opts) : this.recognizeUnits(planOcrUnits(strokes, UNIT_GAP), elementsById, opts);
  }

  /**
   * Recognise all units with Azure. Cached units are free; others are sent to Azure if
   * `network` is true, the service is configured and we are online.
   */
  private async recognizeUnits(
    units: ReadonlyArray<OcrUnit>,
    elementsById: ReadonlyMap<string, SceneElement>,
    opts: { network: boolean; deadline: number },
  ): Promise<RecognizeOutcome> {
    const s = this.getSettings();
    const lines: OcrLine[] = [];
    const pendingIds = new Set<string>();
    let requests = 0;
    let status: OcrStatus = "ok";
    let error: string | undefined;
    const configured = isAzureConfigured(s);

    const markPending = (u: OcrUnit) => u.elementIds.forEach((id) => pendingIds.add(id));

    for (const unit of units) {
      // only table lines or underlines: nothing to read
      if (unit.renderIds.length === 0) continue;
      const cached = this.cache.get(unit.key);
      if (cached) {
        cached.t = Date.now();
        lines.push(...cached.lines);
        continue;
      }
      if (!configured) {
        status = "not-configured";
        markPending(unit);
        continue;
      }
      if (!opts.network || status === "offline" || (status === "error" && error)) {
        if (status === "ok") status = opts.network ? status : "partial";
        markPending(unit);
        continue;
      }
      if (!isOnline()) {
        status = "offline";
        markPending(unit);
        continue;
      }
      if (Date.now() > opts.deadline || !(await this.rateLimit(opts.deadline))) {
        status = "partial";
        markPending(unit);
        continue;
      }
      try {
        const strokes = unit.renderIds.map((id) => elementsById.get(id)).filter((e): e is SceneElement => !!e);
        const png = await renderStrokesPng(unit.plan, strokes);
        requests++;
        const imageLines = await this.recognizePng(png);
        if (!imageLines) throw new Error("No result");
        const sceneLines = mapOcrResult({ lines: imageLines }, (r) => imageRectToScene(unit.plan, r)).lines;
        this.cache.set(unit.key, { t: Date.now(), lines: sceneLines });
        this.scheduleSave();
        lines.push(...sceneLines);
        this.lastError = null;
      } catch (e) {
        markPending(unit);
        if (e instanceof OfflineError) {
          status = "offline";
        } else {
          status = "error";
          error = e instanceof Error ? e.message : String(e);
          this.lastError = error;
          if (e instanceof AzureHttpError && e.status === 429) {
            // back off: pretend the minute is full
            const now = Date.now();
            this.requestTimes = Array.from({ length: s.requestsPerMinute }, () => now);
          }
          console.warn("Ink Notebook: handwriting recognition failed", e);
        }
      }
    }
    if (status === "partial" && pendingIds.size === 0) status = "ok";
    return { lines, pendingIds, status, error, requests };
  }

  // ------------------------------------------------------------------ on this device

  private lineKey(line: LineRef): string {
    return `local1:${this.getSettings().localLanguage}:${line.key}`;
  }

  /** Read a line, or wait for it if it is being read. The result is cached even if nobody waits any more. */
  private readLine(plan: LinePlan): Promise<OcrLine[]> {
    const key = this.lineKey(plan);
    let job = this.reading.get(key);
    if (!job) {
      job = this.local
        // the worker takes the ink over: it gets a copy
        .recognize(
          plan.strokes.map((x) => x.slice()),
          plan.minHeight,
        )
        .then((words) => {
          const line = lineFromWords(plan.strokes, words);
          const lines = line ? [line] : [];
          this.cache.set(key, { t: Date.now(), lines });
          this.scheduleSave(20000);
          return lines;
        })
        .finally(() => this.reading.delete(key));
      this.reading.set(key, job);
    }
    return job;
  }

  /** Resolves when every line asked for is read (or failed). */
  async settled(): Promise<void> {
    while (this.reading.size > 0) await Promise.allSettled([...this.reading.values()]);
  }

  /** The lines of a page; those of an unchanged page that were all read are remembered. */
  private linesOf(strokes: ReadonlyArray<SceneElement>, at: Pt): LineRef[] | LinePlan[] {
    const signature = pageSignature(strokes, at);
    const known = this.plans.get(signature);
    if (known?.every((l) => this.cache.has(this.lineKey(l)))) return known;
    // long straight lines (of tables, underlines) are not writing
    const writing = new Set(planOcrUnits(strokes, UNIT_GAP).flatMap((u) => u.renderIds));
    const plans = planLines(
      strokes.filter((s) => writing.has(s.id)),
      at,
    );
    this.plans.delete(signature);
    this.plans.set(
      signature,
      plans.map(({ strokeIds, key, origin }) => ({ strokeIds, key, origin })),
    );
    if (this.plans.size > PLAN_LIMIT) this.plans.delete(this.plans.keys().next().value!);
    return plans;
  }

  private async readPages(
    strokes: ReadonlyArray<SceneElement>,
    elementsById: ReadonlyMap<string, SceneElement>,
    opts: { network: boolean; deadline: number },
  ): Promise<RecognizeOutcome> {
    const pages = [...elementsById.values()].filter((e) => ["paper", "pdf-page", "image-page"].includes(getInkData(e)?.role ?? "")).map((e) => elementRect(e));
    const pendingIds = new Set<string>();
    const found: OcrLine[][] = [];
    let status: OcrStatus = "ok";
    let error: string | undefined;
    let requests = 0;
    const jobs: Promise<void>[] = [];
    // what is not read by the deadline goes on in the background
    const late = Symbol("late");
    let timer = 0;
    const deadline = new Promise<typeof late>((r) => (timer = window.setTimeout(() => r(late), Math.max(0, opts.deadline - Date.now()))));
    let busySince = performance.now();
    for (const { at, strokes: onPage } of strokesByPage(strokes, pages)) {
      for (const line of this.linesOf(onPage, at)) {
        const i = found.push([]) - 1;
        const place = (lines: OcrLine[]) => (found[i] = lines.map((l) => moveLine(l, { x: at.x + line.origin.x, y: at.y + line.origin.y })));
        const pending = (why: OcrStatus) => {
          for (const id of line.strokeIds) pendingIds.add(id);
          if (status !== "error") status = why;
        };
        const cached = this.cache.get(this.lineKey(line));
        if (cached) {
          cached.t = Date.now();
          place(cached.lines);
        } else if (!this.local.installed) pending("not-configured");
        else if (!opts.network || !("strokes" in line)) pending("partial");
        else {
          requests++;
          jobs.push(
            Promise.race([this.readLine(line), deadline]).then(
              (r) => {
                if (r === late) pending("partial");
                else place(r as OcrLine[]);
              },
              (e) => {
                error = e instanceof Error ? e.message : String(e);
                pending("error");
              },
            ),
          );
        }
      }
      // a long notebook must not hold up the pen: let the window do its work between the pages
      if (performance.now() - busySince > 10) {
        await new Promise((r) => window.setTimeout(r, 0));
        busySince = performance.now();
      }
    }
    await Promise.all(jobs);
    window.clearTimeout(timer);
    if (error) console.warn("Ink Notebook: on-device handwriting recognition failed", error);
    if (requests > 0) this.lastError = error ?? null;
    return { lines: found.flat(), pendingIds, status, error, requests };
  }

  /** Check endpoint and key with a tiny test image. Returns the working API version. */
  async testConnection(png: ArrayBuffer): Promise<{ api: ApiVersion; text: string }> {
    const s = this.getSettings();
    const base = {
      endpoint: s.azureEndpoint,
      key: s.azureKey,
      language: s.azureLanguage,
      timeoutMs: Math.max(10000, s.transcribeTimeoutSec * 1000),
    };
    const order: ApiVersion[] = s.azureApi === "auto" ? ["v4", "v3.2"] : [s.azureApi];
    let lastErr: unknown = null;
    for (const api of order) {
      try {
        const result = await recognize(png, { ...base, api });
        if (s.azureApi === "auto") {
          s.azureDetectedApi = api;
          await this.saveSettings();
        }
        return { api, text: result.lines.map((l) => l.text).join(" ") };
      } catch (e) {
        lastErr = e;
        if (!(s.azureApi === "auto" && isApiUnavailable(e))) break;
      }
    }
    throw lastErr instanceof Error ? lastErr : new Error(String(lastErr));
  }
}
