/**
 * Turns the output of the recognition model into text. For every step along
 * the line the model gives the probability of each character (or of none,
 * index 0: CTC). A beam search follows the most likely readings and prefers
 * words of the user's languages, so "tc ge vpstairs" becomes "to go upstairs",
 * while clearly written names and abbreviations stay as they are.
 */

/** Weights found with real handwriting (half of the lines to choose, the other half to check). */
const WORD_WEIGHT = 0.5;
const WORD_BONUS = 4;
const UNKNOWN_PENALTY = 6;
const BEAM = 16;
const CANDIDATES = 6;

export class Lexicon {
  private words = new Map<string, number>();
  private prefixes = new Set<string>();

  /** Each list has "word count" lines, the most frequent word first. */
  constructor(lists: ReadonlyArray<string>) {
    for (const list of lists) {
      const entries: [string, number][] = [];
      let total = 0;
      for (const line of list.split("\n")) {
        const k = line.indexOf(" ");
        if (k <= 0) continue;
        const n = Number(line.slice(k + 1));
        if (!(n > 0)) continue;
        entries.push([line.slice(0, k).normalize("NFC"), n]);
        total += n;
      }
      for (const [w, n] of entries) {
        const p = Math.log(n / total);
        const known = this.words.get(w);
        if (known === undefined || known < p) this.words.set(w, p);
        for (let i = 1; i <= w.length; i++) this.prefixes.add(w.slice(0, i));
      }
    }
  }

  get size(): number {
    return this.words.size;
  }

  /** Log frequency of a word (lower case), or undefined. */
  get(word: string): number | undefined {
    return this.words.get(word);
  }

  isPrefix(s: string): boolean {
    return this.prefixes.has(s);
  }
}

export interface DecodedWord {
  text: string;
  /** 0–1: how sure the model is of the characters. */
  confidence: number;
  /** Read clearly, and in the word list (two letters or more). */
  known: boolean;
  /** First and last step of the word, for its position on the line. */
  start: number;
  end: number;
}

export interface DecodedLine {
  text: string;
  words: DecodedWord[];
}

const LETTER_RE = /\p{L}/u;
const isLetter = (c: string) => (c >= "a" && c <= "z") || (c >= "A" && c <= "Z") || (c > "\x7f" && LETTER_RE.test(c));

function logAdd(a: number, b: number): number {
  if (a < b) [a, b] = [b, a];
  return b === -Infinity ? a : a + Math.log1p(Math.exp(b - a));
}

interface Beam {
  text: string;
  /** Index of the last character, and the reading without it. */
  last: number;
  /** Probability of the reading ending with "none" / with its last character. */
  blank: number;
  char: number;
  /** Score of the finished words. */
  words: number;
  /** The word being written (lower case) and whether a known word can still begin like that. */
  word: string;
  known: boolean;
}

function finishWord(b: Beam, lex: Lexicon): number {
  if (!b.word || !b.known) return 0;
  // the lists split contractions ("don't" → "don")
  const p = lex.get(b.word) ?? lex.get(b.word.split("'")[0]);
  return p === undefined ? -UNKNOWN_PENALTY : WORD_WEIGHT * p + WORD_BONUS;
}

/** probs: steps × chars.length probabilities; chars[0] is "none". */
export function decodeLine(probs: ArrayLike<number>, steps: number, chars: ReadonlyArray<string>, lex: Lexicon | null): DecodedLine {
  const n = chars.length;
  const lexicon = lex ?? new Lexicon([]);
  const useWords = lexicon.size > 0;
  let beams: Beam[] = [{ text: "", last: 0, blank: 0, char: -Infinity, words: 0, word: "", known: true }];

  const extend = (b: Beam, i: number): Beam => {
    const c = chars[i];
    const next: Beam = { text: b.text + c, last: i, blank: -Infinity, char: -Infinity, words: b.words, word: "", known: true };
    if (!useWords) return next;
    const apostrophe = (c === "'" || c === "’") && b.word !== "";
    if (apostrophe || isLetter(c)) {
      next.word = b.word + (apostrophe ? "'" : c.toLowerCase());
      next.known = b.known;
      if (b.known && !next.word.includes("'") && !lexicon.isPrefix(next.word)) {
        next.known = false;
        next.words -= UNKNOWN_PENALTY;
      }
    } else next.words += finishWord(b, lexicon);
    return next;
  };

  const top = new Int32Array(CANDIDATES);
  for (let t = 0; t < steps; t++) {
    const row = t * n;
    // the most likely characters of this step
    let count = 0;
    for (let i = 0; i < n; i++) {
      const p = probs[row + i];
      if (p < 1e-4 && count > 0) continue;
      let k = count < CANDIDATES ? count++ : CANDIDATES;
      while (k > 0 && probs[row + top[k - 1]] < p) {
        if (k < CANDIDATES) top[k] = top[k - 1];
        k--;
      }
      if (k < CANDIDATES) top[k] = i;
    }
    // nothing but "none": the readings stay as they are
    if (top[0] === 0 && probs[row] > 0.9999) {
      for (const b of beams) {
        b.blank = logAdd(b.blank, b.char);
        b.char = -Infinity;
      }
      continue;
    }
    const next = new Map<string, Beam>();
    const keep = (b: Beam): Beam => {
      let x = next.get(b.text);
      if (!x) next.set(b.text, (x = { ...b, blank: -Infinity, char: -Infinity }));
      return x;
    };
    const grow = (b: Beam, i: number): Beam => {
      const text = b.text + chars[i];
      let x = next.get(text);
      if (!x) next.set(text, (x = extend(b, i)));
      return x;
    };
    for (const b of beams) {
      const total = logAdd(b.blank, b.char);
      for (let k = 0; k < count; k++) {
        const i = top[k];
        const l = Math.log(Math.max(1e-12, probs[row + i]));
        if (i === 0) {
          const x = keep(b);
          x.blank = logAdd(x.blank, total + l);
        } else if (i === b.last) {
          // the same character goes on, or comes again after "none"
          const x = keep(b);
          x.char = logAdd(x.char, b.char + l);
          if (b.blank > -Infinity) {
            const y = grow(b, i);
            y.char = logAdd(y.char, b.blank + l);
          }
        } else {
          const y = grow(b, i);
          y.char = logAdd(y.char, total + l);
        }
      }
    }
    beams = [...next.values()]
      .map((b) => ({ b, s: logAdd(b.blank, b.char) + b.words }))
      .sort((p, q) => q.s - p.s)
      .slice(0, BEAM)
      .map((x) => x.b);
  }
  let best = beams[0];
  let bestScore = -Infinity;
  for (const b of beams) {
    const s = logAdd(b.blank, b.char) + b.words + finishWord(b, lexicon);
    if (s > bestScore) {
      best = b;
      bestScore = s;
    }
  }
  return align(best.text, probs, steps, chars, lexicon);
}

/** Where the characters of the text are on the line (the most likely path through them), as words. */
function align(text: string, probs: ArrayLike<number>, steps: number, chars: ReadonlyArray<string>, lexicon: Lexicon): DecodedLine {
  const symbols = [...text].map((c) => chars.indexOf(c));
  const m = symbols.length;
  if (m === 0 || steps < m) return { text: "", words: [] };
  // states: none, char 1, none, char 2, …, none
  const states = 2 * m + 1;
  const n = chars.length;
  const sym = (s: number) => (s % 2 === 0 ? 0 : symbols[(s - 1) / 2]);
  let score = new Float64Array(states).fill(-Infinity);
  const from = new Uint8Array(steps * states);
  for (let t = 0; t < steps; t++) {
    const now = new Float64Array(states).fill(-Infinity);
    for (let s = 0; s < states; s++) {
      let best = t === 0 ? (s <= 1 ? 0 : -Infinity) : score[s];
      let step = 0;
      if (t > 0 && s > 0 && score[s - 1] > best) {
        best = score[s - 1];
        step = 1;
      }
      if (t > 0 && s > 1 && s % 2 === 1 && sym(s) !== sym(s - 2) && score[s - 2] > best) {
        best = score[s - 2];
        step = 2;
      }
      from[t * states + s] = step;
      now[s] = best + Math.log(Math.max(1e-12, probs[t * n + sym(s)]));
    }
    score = now;
  }
  const first = new Int32Array(m).fill(-1);
  const last = new Int32Array(m).fill(-1);
  const peak = new Float64Array(m);
  let s = score[states - 1] >= score[states - 2] ? states - 1 : states - 2;
  for (let t = steps - 1; t >= 0; t--) {
    if (s % 2 === 1) {
      const k = (s - 1) / 2;
      first[k] = t;
      if (last[k] < 0) last[k] = t;
      peak[k] = Math.max(peak[k], probs[t * n + symbols[k]]);
    }
    s -= from[t * states + s];
  }
  const words: DecodedWord[] = [];
  const letters = [...text];
  for (let k = 0; k < m; k++) {
    if (/\s/.test(letters[k])) continue;
    let e = k;
    let sum = 0;
    while (e < m && !/\s/.test(letters[e])) sum += peak[e++];
    const word = letters.slice(k, e).join("");
    const confidence = sum / (e - k);
    const plain = word.replace(/^[^\p{L}]+|[^\p{L}]+$/gu, "").toLowerCase();
    words.push({ text: word, confidence, known: confidence >= 0.75 && plain.length > 1 && lexicon.get(plain) !== undefined, start: first[k], end: last[e - 1] });
    k = e;
  }
  return { text: words.map((w) => w.text).join(" "), words };
}
