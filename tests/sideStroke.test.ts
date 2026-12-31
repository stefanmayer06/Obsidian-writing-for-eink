import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { InputRouter } from "../src/ink/input";
import { paperPage } from "../src/core/ink/model";
import { DEFAULT_TOOL_STATE } from "../src/ink/types";
import type { InkSurface } from "../src/ink/surface";

type Listener = (e: unknown) => void;

class FakeElement {
  listeners = new Map<string, Listener[]>();
  ownerDocument: { activeElement: unknown; elementFromPoint: (x: number, y: number) => FakeElement | null };
  private ui: boolean;
  private children = new Set<FakeElement>();

  constructor(ui = false) {
    this.ui = ui;
    this.ownerDocument = { activeElement: null, elementFromPoint: () => this };
  }

  addChild(el: FakeElement): void {
    this.children.add(el);
  }
  contains(el: unknown): boolean {
    return el === this || this.children.has(el as FakeElement);
  }
  closest(sel: string): FakeElement | null {
    return sel === ".ink-ui" && this.ui ? this : null;
  }
  addEventListener(name: string, fn: Listener): void {
    const list = this.listeners.get(name) ?? [];
    list.push(fn);
    this.listeners.set(name, list);
  }
  removeEventListener(name: string, fn: Listener): void {
    const list = this.listeners.get(name);
    if (!list) return;
    this.listeners.set(name, list.filter((f) => f !== fn));
  }
  getBoundingClientRect(): DOMRect {
    return { left: 0, top: 0, width: 800, height: 1000, right: 800, bottom: 1000, x: 0, y: 0, toJSON: () => ({}) };
  }
  focus(): void {
    this.ownerDocument.activeElement = this;
  }
  setPointerCapture(): void {}
  dispatch(name: string, ev: Record<string, unknown>): void {
    for (const fn of this.listeners.get(name) ?? []) fn(ev);
  }
}

function makeSurface(sideButton: "eraser" | "lasso" | "none" = "eraser") {
  const el = new FakeElement(false);
  const page = paperPage();
  const beginWork = vi.fn();
  const endWork = vi.fn();
  const clearWet = vi.fn();
  const setSelection = vi.fn();
  const surface = {
    el,
    page,
    tools: { ...DEFAULT_TOOL_STATE, tool: "pen" as const, eraser: "partial" as const },
    settings: {
      fingerDrawing: false,
      sideButton,
      pressure: true,
      twoFingerUndo: true,
      threeFingerRedo: true,
      swipePages: true,
      scribbleErase: false,
      holdToShape: false,
    },
    view: { scale: 1, ox: 0, oy: 0 },
    width: 800,
    height: 1000,
    scrolling: false,
    meta: { handLinks: {} },
    images: {},
    host: { openLink: vi.fn() },
    hidden: new Set<string>(),
    selectionOverlay: { update: vi.fn(), handleAt: () => null },
    toPage: (cx: number, cy: number) => ({ x: cx, y: cy }),
    activatePageAt: vi.fn(),
    strokeIndex: () => ({ query: () => [] }),
    beginWork,
    setWork: vi.fn(),
    endWork,
    clearWet,
    wetContext: () => ({
      save: vi.fn(),
      restore: vi.fn(),
      beginPath: vi.fn(),
      moveTo: vi.fn(),
      lineTo: vi.fn(),
      stroke: vi.fn(),
      setLineDash: vi.fn(),
      lineWidth: 1,
      strokeStyle: "",
    }),
    selectionBounds: () => null,
    setSelection,
    renderRect: vi.fn(),
    renderAll: vi.fn(),
    commitPage: vi.fn(),
    clampView: vi.fn(),
  } as unknown as InkSurface;
  return { el, surface, beginWork, endWork, clearWet, setSelection };
}

describe("InputRouter Bridge side-button strokes", () => {
  const origWindow = globalThis.window;
  const origElement = globalThis.Element;

  beforeEach(() => {
    (globalThis as Record<string, unknown>).window = { clearTimeout, setTimeout };
    (globalThis as Record<string, unknown>).Element = FakeElement;
  });

  afterEach(() => {
    (globalThis as Record<string, unknown>).window = origWindow;
    (globalThis as Record<string, unknown>).Element = origElement;
  });

  it("drives the configured eraser tool and cleans up on up", () => {
    const { surface, beginWork, endWork } = makeSurface("eraser");
    const router = new InputRouter(surface);
    router.onSideStroke({ phase: "down", x: 100, y: 120, t: 1700000000000 });
    expect(router.busy).toBe(true);
    expect(beginWork).toHaveBeenCalledTimes(1);

    router.onSideStroke({ phase: "move", x: 140, y: 150, t: 1700000000010 });
    router.onSideStroke({ phase: "up", x: 160, y: 160, t: 1700000000020 });
    expect(router.busy).toBe(false);
    expect(endWork).toHaveBeenCalledTimes(1);
    router.destroy();
  });

  it("ignores side strokes that start over a .ink-ui element", () => {
    const { el, surface, beginWork } = makeSurface("eraser");
    const uiBtn = new FakeElement(true);
    el.addChild(uiBtn);
    el.ownerDocument.elementFromPoint = () => uiBtn;

    const router = new InputRouter(surface);
    router.onSideStroke({ phase: "down", x: 20, y: 20, t: 100 });
    expect(router.busy).toBe(false);
    expect(beginWork).not.toHaveBeenCalled();
    router.destroy();
  });

  it("finishes an active side stroke when cancelSideStroke is called on socket drop", () => {
    const { surface, endWork } = makeSurface("eraser");
    const router = new InputRouter(surface);
    router.onSideStroke({ phase: "down", x: 100, y: 100, t: 100 });
    expect(router.busy).toBe(true);

    router.cancelSideStroke();
    expect(router.busy).toBe(false);
    expect(endWork).toHaveBeenCalledTimes(1);
    router.destroy();
  });

  it("hands off to the native physical tail eraser when sideButton is lasso", () => {
    const { el, surface, beginWork, clearWet } = makeSurface("lasso");
    const router = new InputRouter(surface);

    // Bridge side-stroke arrives first and speculatively starts lasso
    router.onSideStroke({ phase: "down", x: 100, y: 100, t: 100 });
    expect(router.busy).toBe(true);
    expect(beginWork).not.toHaveBeenCalled();

    // Native PointerEvent arrives with buttons: 32 (physical tail eraser)
    el.dispatch("pointerdown", {
      pointerType: "pen",
      pointerId: 7,
      button: 5,
      buttons: 32,
      pressure: 0.4,
      clientX: 100,
      clientY: 100,
      timeStamp: 10,
      target: el,
      stopPropagation: vi.fn(),
      preventDefault: vi.fn(),
    });
    // Speculative lasso was cancelled and native EraserSession took over
    expect(clearWet).toHaveBeenCalled();
    expect(beginWork).toHaveBeenCalledTimes(1);
    router.destroy();
  });

  it("keeps the bridge eraser session if Chromium drops the side-button bit (buttons: 1)", () => {
    const { el, surface, beginWork, endWork } = makeSurface("eraser");
    const router = new InputRouter(surface);

    router.onSideStroke({ phase: "down", x: 100, y: 100, t: 100 });
    expect(beginWork).toHaveBeenCalledTimes(1);

    // Chromium reports buttons: 1 (normal pen) for the same stroke (crbug.com/816504)
    el.dispatch("pointerdown", {
      pointerType: "pen",
      pointerId: 8,
      button: 0,
      buttons: 1,
      pressure: 0.4,
      clientX: 100,
      clientY: 100,
      timeStamp: 10,
      target: el,
      stopPropagation: vi.fn(),
      preventDefault: vi.fn(),
    });
    // Bridge eraser session stays active (not cancelled or replaced by pen)
    expect(endWork).not.toHaveBeenCalled();
    router.onSideStroke({ phase: "up", x: 120, y: 120, t: 120 });
    expect(endWork).toHaveBeenCalledTimes(1);
    router.destroy();
  });
});
