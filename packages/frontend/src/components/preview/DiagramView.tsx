'use client';

import { useId, useMemo, useState } from 'react';
import { ZoomIn, ZoomOut } from 'lucide-react';
import { clsx } from 'clsx';
import { layOut, LINE, pathOf, type Placed, type PlacedNode } from '@/lib/diagram/layout';
import { readDiagram, type Diagram } from '@/lib/diagram/mermaid';
import { IconButton } from '@/components/shell/Shell';

export type Tone = 'plain' | 'good' | 'warn' | 'bad' | 'now';

const EDGE: Record<Tone, string> = {
  plain: 'stroke-gray-700', good: 'stroke-success', warn: 'stroke-warning', bad: 'stroke-error', now: 'stroke-accent',
};
const NOTE: Record<Tone, string> = {
  plain: 'fill-gray-500', good: 'fill-success', warn: 'fill-warning', bad: 'fill-error', now: 'fill-gray-500',
};
const SMALLEST = 0.7;
const ZOOMS = [0.4, 0.55, 0.7, 0.85, 1, 1.25, 1.5, 2];

interface DiagramViewProps {
  diagram: Diagram;
  /** A second line in a block. */
  notes?: Record<string, string>;
  tones?: Record<string, Tone>;
  chosen?: string | null;
  onChoose?: (id: string) => void;
  label: string;
}

/** A flowchart. With ``onChoose`` its blocks are buttons. */
export function DiagramView({ diagram, notes, tones = {}, chosen = null, onChoose, label }: DiagramViewProps) {
  const placed = useMemo(() => layOut(diagram, notes), [diagram, notes]);
  // Without a choice of its own the picture is as wide as there is room, as long as it can be read.
  const [zoom, setZoom] = useState<number | null>(null);
  const step = (by: 1 | -1) => setZoom((now) => ZOOMS[Math.min(ZOOMS.length - 1, Math.max(0, ZOOMS.indexOf(now ?? 1) + by))]);
  return (
    <figure>
      <div className="flex justify-end">
        <IconButton label="Smaller" onClick={() => step(-1)}><ZoomOut size={15} /></IconButton>
        <IconButton label="Larger" onClick={() => step(1)}><ZoomIn size={15} /></IconButton>
        {zoom !== null && <button onClick={() => setZoom(null)} className="px-2 text-xs text-gray-500 hover:text-gray-100">Fit</button>}
      </div>
      <div className="overflow-auto">
        <Picture placed={placed} zoom={zoom} tones={tones} chosen={chosen} onChoose={onChoose} label={label} />
      </div>
    </figure>
  );
}

function Picture({ placed, zoom, tones, chosen, onChoose, label }: {
  placed: Placed; zoom: number | null; tones: Record<string, Tone>; chosen: string | null; onChoose?: (id: string) => void; label: string;
}) {
  const head = useId();
  const { width, height, nodes, groups, edges, across } = placed;
  const near = (from: string, to: string) => chosen !== null && (from === chosen || to === chosen);
  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      style={zoom === null ? { width: '100%', maxWidth: width, minWidth: width * SMALLEST } : { width: width * zoom, maxWidth: 'none' }}
      className="mx-auto block font-sans"
      role={onChoose ? 'group' : 'img'}
      aria-label={label}
    >
      <defs>
        {[false, true].map((strong) => (
          <marker key={String(strong)} id={`${head}${strong}`} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" orient="auto-start-reverse" markerUnits="userSpaceOnUse">
            <path d="M0,0.5 L7.5,4 L0,7.5 z" className={strong ? 'fill-gray-300' : 'fill-gray-600'} />
          </marker>
        ))}
      </defs>
      {groups.map((group) => (
        <g key={group.id}>
          <rect x={group.x} y={group.y} width={group.width} height={group.height} rx={12} className="fill-surface-raised stroke-surface-overlay" />
          <text x={group.x + 14} y={group.y + 21} fontSize={13} className="fill-gray-500">{group.text}</text>
        </g>
      ))}
      {edges.map((edge, index) => {
        const strong = near(edge.from, edge.to);
        return (
          <path
            key={index}
            d={pathOf(edge.points, across)}
            fill="none"
            strokeWidth={strong ? 2 : 1.3}
            strokeDasharray={edge.dashed ? '5 4' : undefined}
            markerEnd={edge.forth ? `url(#${head}${strong})` : undefined}
            markerStart={edge.back ? `url(#${head}${strong})` : undefined}
            className={clsx(strong ? 'stroke-gray-300' : 'stroke-gray-600', chosen !== null && !strong && 'opacity-60')}
          />
        );
      })}
      {nodes.map((node) => <Block key={node.id} node={node} tone={tones[node.id] ?? 'plain'} chosen={node.id === chosen} onChoose={onChoose} />)}
      {edges.map((edge, index) => edge.labelLines.length > 0 && (
        <text
          key={index}
          x={edge.label.x}
          y={edge.label.y - ((edge.labelLines.length - 1) * LINE) / 2 + 4}
          fontSize={12.5}
          textAnchor="middle"
          paintOrder="stroke"
          strokeWidth={6}
          className="fill-gray-400 stroke-surface"
        >
          {edge.labelLines.map((line, at) => <tspan key={at} x={edge.label.x} dy={at ? LINE : 0}>{line}</tspan>)}
        </text>
      ))}
    </svg>
  );
}

function Block({ node, tone, chosen, onChoose }: { node: PlacedNode; tone: Tone; chosen: boolean; onChoose?: (id: string) => void }) {
  const { x, y, width, height, shape, lines, note } = node;
  const middle = x + width / 2;
  const rounded = shape === 'round' ? Math.min(height / 2, 22) : shape === 'store' ? 14 : 8;
  const press = onChoose && {
    role: 'button',
    tabIndex: 0,
    'aria-pressed': chosen,
    'aria-label': [lines.join(' '), note].filter(Boolean).join(', '),
    onClick: () => onChoose(node.id),
    onKeyDown: (e: React.KeyboardEvent) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onChoose(node.id); } },
  };
  return (
    <g {...press} className={clsx(onChoose && 'cursor-pointer')}>
      <rect
        x={x} y={y} width={width} height={height} rx={rounded}
        strokeWidth={chosen ? 2.5 : 1.4}
        className={clsx(chosen ? 'fill-surface-elevated stroke-accent' : ['fill-surface-card', EDGE[tone]], shape === 'choice' && '[stroke-dasharray:2_3]')}
      />
      <text x={middle} y={y + 10 + LINE - 4} textAnchor="middle" fontSize={14} className="fill-gray-100">
        {lines.map((line, at) => <tspan key={at} x={middle} dy={at ? LINE : 0}>{line}</tspan>)}
        {note && <tspan x={middle} dy={LINE} fontSize={12} className={NOTE[tone]}>{note}</tspan>}
      </text>
    </g>
  );
}

/** A diagram as it stands in a document. One that cannot be drawn is shown as text, with the reason. */
export function DiagramText({ text }: { text: string }) {
  const [diagram, problem] = useMemo((): [Diagram | null, string] => {
    try {
      return [readDiagram(text), ''];
    } catch (err) {
      return [null, (err as Error).message];
    }
  }, [text]);
  if (diagram) return <DiagramView diagram={diagram} label="Diagram" />;
  return (
    <div>
      <p className="text-sm text-gray-500">{problem}</p>
      <pre className="mt-2 overflow-x-auto font-mono text-xs text-gray-300">{text}</pre>
    </div>
  );
}
