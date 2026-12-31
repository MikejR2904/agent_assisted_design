'use client';

import { useMemo, useState } from 'react';
import { DiagramView } from '@/components/preview/DiagramView';
import { FIELD, PLAIN, QUIET } from '@/components/settings/controls';
import type { DesignItem, DesignMap } from '@/lib/agentChat/types';
import { count, linksDrawing, linksOf, reach } from '@/lib/diagram/maps';
import { Beside, FileLink, Part } from './parts';

const KINDS: Array<[DesignItem['kind'], string]> = [
  ['decision', 'Decisions'], ['requirement', 'Requirements'], ['value', 'Numbers'], ['assumption', 'Assumptions'], ['test', 'Tests'],
];

/** What one item of the specification needs, and what has to be looked at again when it changes. */
export function LinksMap({ map, chosen, onItem, onOpenFile }: {
  map: DesignMap; chosen: string | null; onItem: (id: string | null) => void; onOpenFile: (path: string) => void;
}) {
  const [all, setAll] = useState(false);
  const links = useMemo(() => linksOf(map), [map]);
  const known = chosen !== null && map.items[chosen] ? chosen : null;
  const drawing = useMemo(() => (known ? linksDrawing(map, links, known, all) : null), [map, links, known, all]);
  if (!known || !drawing) return <Choose map={map} onItem={onItem} />;
  const item = map.items[known];
  const reached = reach(known, links.neededBy);
  const kinds = KINDS.map(([kind, title]) => [title.toLowerCase(), reached.filter((id) => map.items[id].kind === kind).length] as const).filter(([, number]) => number > 0);
  return (
    <>
      <div className="mb-4 flex gap-4">
        <button onClick={() => onItem(null)} className={QUIET}>All items</button>
        <button onClick={() => setAll(!all)} aria-pressed={all} className={QUIET}>{all ? 'Only the nearest' : 'Everything behind it'}</button>
      </div>
      <Beside wide={all} picture={<DiagramView {...drawing} chosen={known} onChoose={onItem} label={`What ${known} needs and what needs it`} />}>
        <div>
          <h2 className="font-mono text-base text-gray-100">{known}</h2>
          {item.state && <p className={item.state === 'open' ? 'text-warning' : 'text-gray-500'}>{item.state}</p>}
          <p className="mt-1">{item.text}</p>
          {item.more && <p className="mt-2 text-gray-500">{item.more}</p>}
        </div>
        <Part title="When it changes">
          {reached.length === 0 ? 'Nothing else needs it.' : `Look again at ${kinds.map(([title, number]) => `${number} ${number === 1 ? title.slice(0, -1) : title}`).join(', ')}.`}
        </Part>
        {item.source && <Part title="Source">{item.source}</Part>}
        <Part title="Stands in"><FileLink path={item.path} onOpenFile={onOpenFile} /></Part>
        <p className="text-xs text-gray-500">On the left is what it needs, on the right what needs it. {count(drawing.diagram.nodes.length, 'item')} shown.</p>
      </Beside>
    </>
  );
}

function Choose({ map, onItem }: { map: DesignMap; onItem: (id: string) => void }) {
  const [find, setFind] = useState('');
  const [kind, setKind] = useState<DesignItem['kind']>('decision');
  const words = find.toLowerCase().split(/\s+/).filter(Boolean);
  const found = Object.entries(map.items).filter(([id, item]) => (
    words.length ? words.every((word) => `${id} ${item.text}`.toLowerCase().includes(word)) : item.kind === kind
  ));
  return (
    <div className="mx-auto max-w-3xl">
      <input value={find} onChange={(e) => setFind(e.target.value)} placeholder="Find a requirement, a number or a decision" aria-label="Find an item" className={`${FIELD} w-full`} />
      {!words.length && (
        <div className="mt-3 flex flex-wrap gap-2">
          {KINDS.map(([name, title]) => <button key={name} onClick={() => setKind(name)} aria-pressed={kind === name} className={`${PLAIN} ${kind === name ? 'bg-surface-elevated' : ''}`}>{title}</button>)}
        </div>
      )}
      <ul className="mt-4">
        {found.map(([id, item]) => (
          <li key={id} className="border-b border-surface-overlay">
            <button onClick={() => onItem(id)} className="flex w-full gap-4 py-2 text-left text-sm hover:bg-surface-raised">
              <span className="w-44 flex-shrink-0 break-all font-mono text-xs leading-5 text-gray-500">{id}</span>
              <span className="text-gray-300">{item.text}{item.state === 'open' && <span className="ml-2 text-xs text-warning">open</span>}</span>
            </button>
          </li>
        ))}
      </ul>
      {found.length === 0 && <p className="text-sm text-gray-500">Nothing found.</p>}
    </div>
  );
}
