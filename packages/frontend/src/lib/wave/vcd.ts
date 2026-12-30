/** One signal of a value change dump. ``times`` and ``values`` have the same length. */
export interface Signal {
  /** With the modules it is in, such as ``tb.dut.count``. */
  path: string;
  width: number;
  real: boolean;
  times: number[];
  /** Digits 0, 1, x and z from the highest bit on, or a decimal number for a real one. */
  values: string[];
}

export interface Waves {
  timescale: string;
  end: number;
  signals: Signal[];
  /** The file holds more changes than are shown. */
  cut: boolean;
}

const MOST_CHANGES = 2_000_000;

/** Reads what ``$dumpvars`` writes (IEEE 1364, chapter 18). */
export function readVcd(text: string): Waves {
  const begin = text.indexOf('$enddefinitions');
  if (begin < 0) throw new Error('This file has no $enddefinitions, so it is no value change dump, or it is cut off.');
  const signals: Signal[] = [];
  const byCode = new Map<string, Signal>();
  let timescale = '';
  const scopes: string[] = [];
  for (const [, word, rest] of text.slice(0, begin).matchAll(/\$(\w+)\s+([\s\S]*?)\s*\$end/g)) {
    const parts = rest.trim().split(/\s+/);
    if (word === 'timescale') timescale = parts.join('');
    else if (word === 'scope') scopes.push(parts[1] ?? '');
    else if (word === 'upscope') scopes.pop();
    else if (word === 'var') {
      const [type, width, code, ...name] = parts;
      const known = byCode.get(code);
      // Two names of one net share its changes.
      const signal: Signal = {
        path: [...scopes, name.join('')].join('.'),
        width: Number(width) || 1,
        real: type === 'real' || type === 'realtime',
        times: known?.times ?? [],
        values: known?.values ?? [],
      };
      if (!known) byCode.set(code, signal);
      signals.push(signal);
    }
  }

  let now = 0;
  let count = 0;
  let cut = false;
  const change = (code: string, value: string) => {
    const signal = byCode.get(code);
    if (!signal) return;
    const last = signal.times.length - 1;
    if (last >= 0 && signal.values[last] === value) return;
    if (last >= 0 && signal.times[last] === now) signal.values[last] = value;
    else {
      signal.times.push(now);
      signal.values.push(value);
      count += 1;
    }
  };
  const words = /\S+/g;
  words.lastIndex = text.indexOf('$end', begin + 1) + 4;
  let vector: string | null = null;
  for (let found = words.exec(text); found; found = words.exec(text)) {
    const word = found[0];
    if (vector !== null) {
      const signal = byCode.get(word);
      if (signal) change(word, signal.real ? vector : full(vector, signal.width));
      vector = null;
    } else if (word[0] === '#') {
      now = Number(word.slice(1));
      if (count > MOST_CHANGES) { cut = true; break; }
    } else if (/^[bBrR]/.test(word)) vector = word.slice(1).toLowerCase();
    else if (/^[01xXzZ]/.test(word)) change(word.slice(1), word[0].toLowerCase());
    else if (word === '$comment') words.lastIndex = Math.max(text.indexOf('$end', words.lastIndex), words.lastIndex);
  }
  return { timescale, end: now, signals, cut };
}

/** A dump leaves out leading digits: they are x or z when the first one is, and otherwise 0. */
function full(digits: string, width: number): string {
  const first = digits[0];
  return digits.padStart(width, first === 'x' || first === 'z' ? first : '0');
}

/** Which change holds at a time, or -1 before the first one. */
export function indexAt(signal: Signal, time: number): number {
  let low = 0;
  let high = signal.times.length;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (signal.times[middle] <= time) low = middle + 1;
    else high = middle;
  }
  return low - 1;
}

export function shown(signal: Signal, index: number, radix: 'hex' | 'decimal'): string {
  if (index < 0) return '';
  const value = signal.values[index];
  if (signal.real || signal.width === 1) return value;
  if (radix === 'decimal') return /[xz]/.test(value) ? 'x' : BigInt(`0b${value}`).toString();
  const digits = value.padStart(Math.ceil(value.length / 4) * 4, /[xz]/.test(value[0]) ? value[0] : '0');
  return digits.replace(/.{4}/g, (four) =>
    /^[01]+$/.test(four) ? parseInt(four, 2).toString(16) : /^z+$/.test(four) ? 'z' : 'x');
}

export interface Piece {
  x1: number;
  x2: number;
  /** The change that holds here. */
  index: number;
  /** More than one change falls on these pixels. */
  busy: boolean;
}

/** What to draw between two times: at most two pieces for each pixel, however many changes there are. */
export function segments(signal: Signal, from: number, to: number, width: number): Piece[] {
  const scale = width / (to - from);
  const x = (time: number) => Math.min(Math.max((time - from) * scale, 0), width);
  const pieces: Piece[] = [];
  let index = Math.max(indexAt(signal, from), 0);
  let drawn = 0;
  while (index < signal.times.length && signal.times[index] <= to) {
    const next = signal.times[index + 1] ?? Infinity;
    const x1 = Math.max(x(signal.times[index]), drawn);
    const x2 = x(next);
    if (x2 - x1 >= 1 || next > to) {
      pieces.push({ x1, x2, index, busy: false });
      index += 1;
      continue;
    }
    drawn = Math.min(x1 + 1, width);
    const last = pieces[pieces.length - 1];
    if (last?.busy && x1 - last.x2 < 0.01) last.x2 = drawn;
    else pieces.push({ x1, x2: drawn, index, busy: true });
    index = Math.max(indexAt(signal, from + drawn / scale), index + 1);
  }
  return pieces;
}
