'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { Maximize2, ZoomIn, ZoomOut } from 'lucide-react';
import { clsx } from 'clsx';
import { indexAt, readVcd, segments, shown, type Signal, type Waves } from '@/lib/wave/vcd';
import { IconButton } from '@/components/shell/Shell';
import { FIELD } from '@/components/settings/controls';

const ROW = 30;
const TOP = 6;
const LOW = ROW - 6;
const MOST_ROWS = 60;
const LETTER = 7.5;

/** The signals of a value change dump over time. */
export function Waveform({ content }: { content: string }) {
  const [waves, problem] = useMemo((): [Waves | null, string] => {
    try {
      return [readVcd(content), ''];
    } catch (err) {
      return [null, (err as Error).message];
    }
  }, [content]);
  if (!waves) return <p className="p-8 text-center text-sm text-gray-500">{problem}</p>;
  return <Shown waves={waves} />;
}

function Shown({ waves }: { waves: Waves }) {
  const whole = Math.max(waves.end, 1);
  const [view, setView] = useState({ from: 0, to: whole });
  const [cursor, setCursor] = useState<number | null>(null);
  const [find, setFind] = useState('');
  const [radix, setRadix] = useState<'hex' | 'decimal'>('hex');
  const [width, setWidth] = useState(600);
  const area = useRef<HTMLDivElement>(null);
  const span = view.to - view.from;

  useEffect(() => { setView({ from: 0, to: whole }); setCursor(null); }, [waves, whole]);
  useEffect(() => {
    if (!area.current) return;
    const watch = new ResizeObserver(([entry]) => setWidth(Math.max(entry.contentRect.width, 50)));
    watch.observe(area.current);
    return () => watch.disconnect();
  }, []);

  const move = (from: number, size: number) => {
    const kept = Math.min(Math.max(size, 4), whole);
    const start = Math.min(Math.max(from, 0), whole - kept);
    setView({ from: start, to: start + kept });
  };
  const zoom = (factor: number, around = cursor !== null && cursor >= view.from && cursor <= view.to ? cursor : view.from + span / 2) =>
    move(around - (around - view.from) * factor, span * factor);
  const timeAt = (x: number) => view.from + ((x - (area.current?.getBoundingClientRect().left ?? 0)) / width) * span;

  // React listens to the wheel passively, and then the page would scroll as well.
  const wheel = useRef<(e: WheelEvent) => void>(() => undefined);
  wheel.current = (e) => {
    if (!e.ctrlKey && !e.shiftKey && Math.abs(e.deltaX) <= Math.abs(e.deltaY)) return;
    e.preventDefault();
    if (e.ctrlKey) zoom(e.deltaY > 0 ? 1.25 : 0.8, timeAt(e.clientX));
    else move(view.from + ((e.deltaX || e.deltaY) / width) * span, span);
  };
  useEffect(() => {
    const held = area.current;
    const listen = (e: WheelEvent) => wheel.current(e);
    held?.addEventListener('wheel', listen, { passive: false });
    return () => held?.removeEventListener('wheel', listen);
  }, []);

  const words = find.toLowerCase().split(/\s+/).filter(Boolean);
  const found = waves.signals.filter((signal) => words.every((word) => signal.path.toLowerCase().includes(word)));
  const rows = found.slice(0, MOST_ROWS);
  const at = (time: number) => ((time - view.from) / span) * width;
  const ticks = marks(view.from, view.to, Math.max(2, Math.floor(width / 110)));

  return (
    <div
      className="flex h-full flex-col text-sm"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.target instanceof HTMLInputElement) return;
        if (e.key === 'ArrowLeft') move(view.from - span / 10, span);
        else if (e.key === 'ArrowRight') move(view.from + span / 10, span);
        else if (e.key === '+') zoom(0.5);
        else if (e.key === '-') zoom(2);
      }}
    >
      <div className="flex flex-shrink-0 flex-wrap items-center gap-2 px-3 py-2">
        <input value={find} onChange={(e) => setFind(e.target.value)} aria-label="Find a signal" placeholder="Find a signal" className={`w-48 ${FIELD}`} />
        <IconButton label="Zoom in" onClick={() => zoom(0.5)}><ZoomIn size={16} /></IconButton>
        <IconButton label="Zoom out" onClick={() => zoom(2)}><ZoomOut size={16} /></IconButton>
        <IconButton label="Show all of the time" onClick={() => move(0, whole)}><Maximize2 size={15} /></IconButton>
        <button onClick={() => setRadix(radix === 'hex' ? 'decimal' : 'hex')} title="How numbers are written" className="rounded-lg px-2 py-1 text-gray-500 hover:bg-surface-elevated hover:text-gray-100">
          {radix === 'hex' ? 'Hexadecimal' : 'Decimal'}
        </button>
        <span className="ml-auto text-gray-500">
          {cursor === null ? 'Click to read the values at a time' : `Time ${cursor.toLocaleString()}`}
          {waves.timescale && ` · unit ${waves.timescale}`}
        </span>
      </div>
      {waves.cut && <p className="px-3 pb-2 text-warning">The file is larger than what is shown. The end is missing.</p>}
      <div className="min-h-0 flex-1 overflow-y-auto border-t border-surface-overlay">
        <div className="flex">
          <div className="w-72 flex-shrink-0 border-r border-surface-overlay">
            <div style={{ height: ROW }} />
            {rows.map((signal, index) => (
              <div key={index} className="flex items-center gap-2 px-3" style={{ height: ROW }} title={signal.path}>
                <Name path={signal.path} />
                <span className="ml-auto max-w-[8rem] flex-shrink-0 truncate font-mono text-xs text-gray-100">
                  {cursor !== null && shown(signal, indexAt(signal, cursor), radix)}
                </span>
              </div>
            ))}
          </div>
          <div
            ref={area}
            className="relative min-w-0 flex-1 cursor-crosshair overflow-hidden"
            onClick={(e) => setCursor(Math.floor(Math.min(Math.max(timeAt(e.clientX), 0), whole)))}
          >
            <svg width={width} height={(rows.length + 1) * ROW} className="block" role="img" aria-label="Signals over time">
              {ticks.map((time) => (
                <g key={time} className="text-gray-500">
                  <line x1={at(time)} x2={at(time)} y1={ROW - 6} y2="100%" className="stroke-surface-overlay" />
                  <text x={at(time) + 3} y={ROW - 12} className="fill-current text-[11px]">{time.toLocaleString()}</text>
                </g>
              ))}
              {rows.map((signal, index) => (
                <g key={index} transform={`translate(0 ${(index + 1) * ROW})`}>
                  <Track signal={signal} from={view.from} to={view.to} width={width} radix={radix} />
                </g>
              ))}
              {cursor !== null && cursor >= view.from && cursor <= view.to && (
                <line x1={at(cursor)} x2={at(cursor)} y1={0} y2="100%" className="stroke-accent" strokeWidth={1.5} />
              )}
            </svg>
          </div>
        </div>
        {found.length === 0 && <p className="p-6 text-center text-gray-500">No signal has this name.</p>}
        {found.length > rows.length && (
          <p className="p-3 text-center text-gray-500">{rows.length} of {found.length} signals are shown. Look for the others by name.</p>
        )}
      </div>
    </div>
  );
}

function Name({ path }: { path: string }) {
  const cut = path.lastIndexOf('.') + 1;
  return (
    <span className="min-w-0 truncate text-gray-200">
      <span className="text-gray-500">{path.slice(0, cut)}</span>{path.slice(cut)}
    </span>
  );
}

function Track({ signal, from, to, width, radix }: { signal: Signal; from: number; to: number; width: number; radix: 'hex' | 'decimal' }) {
  const pieces = segments(signal, from, to, width);
  if (signal.width === 1 && !signal.real) {
    let path = '';
    let joined = false;
    for (const piece of pieces) {
      if (!piece.busy) path += `${joined ? 'L' : 'M'}${piece.x1} ${level(signal.values[piece.index])}H${piece.x2}`;
      joined = !piece.busy;
    }
    return (
      <>
        {pieces.map((piece, index) => (piece.busy || /[xz]/.test(signal.values[piece.index])) && (
          <rect key={index} x={piece.x1} y={TOP} width={piece.x2 - piece.x1} height={LOW - TOP} className={piece.busy ? 'fill-success/60' : 'fill-error/20'} />
        ))}
        <path d={path} fill="none" className="stroke-success" strokeWidth={1.4} />
      </>
    );
  }
  return (
    <>
      {pieces.map((piece, index) => {
        if (piece.busy) return <rect key={index} x={piece.x1} y={TOP} width={piece.x2 - piece.x1} height={LOW - TOP} className="fill-sky-300/40" />;
        const size = piece.x2 - piece.x1;
        const text = shown(signal, piece.index, radix);
        const fits = Math.floor((size - 8) / LETTER);
        const unknown = /[xz]/.test(signal.values[piece.index]) && !signal.real;
        return (
          <g key={index}>
            <rect x={piece.x1} y={TOP} width={Math.max(size - 1, 0.5)} height={LOW - TOP} rx={3} className={clsx('stroke-sky-300', unknown ? 'fill-error/20' : 'fill-sky-300/10')} strokeWidth={0.8} />
            {fits > 0 && (
              <text x={piece.x1 + 4} y={LOW - 5} className="fill-gray-200 font-mono text-[11px]">
                {text.length <= fits ? text : fits > 1 ? `${text.slice(0, fits - 1)}…` : ''}
              </text>
            )}
          </g>
        );
      })}
    </>
  );
}

const level = (value: string) => (value === '1' ? TOP : value === '0' ? LOW : (TOP + LOW) / 2);

/** Round times for the scale at the top. */
function marks(from: number, to: number, most: number): number[] {
  const rough = (to - from) / most;
  const ten = 10 ** Math.floor(Math.log10(Math.max(rough, 1)));
  const step = [1, 2, 5, 10].map((times) => times * ten).find((size) => size >= rough) ?? ten * 10;
  const found: number[] = [];
  for (let time = Math.ceil(from / step) * step; time <= to; time += step) found.push(time);
  return found;
}
