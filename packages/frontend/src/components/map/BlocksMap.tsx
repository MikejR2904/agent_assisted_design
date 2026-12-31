'use client';

import { useMemo, useState } from 'react';
import { DiagramView } from '@/components/preview/DiagramView';
import { QUIET } from '@/components/settings/controls';
import type { DesignMap } from '@/lib/agentChat/types';
import { blockNotes, count } from '@/lib/diagram/maps';
import { readDiagram, type Diagram } from '@/lib/diagram/mermaid';
import { Beside, FileLink, Items, Part } from './parts';

const COMPONENTS = 'specifications/architectural/components.yaml';

/** How the parts of the design work together, as the diagram of the specification has it. */
export function BlocksMap({ map, onItem, onOpenFile, onAsk }: {
  map: DesignMap; onItem: (id: string) => void; onOpenFile: (path: string) => void; onAsk: (text: string) => void;
}) {
  const [shown, setShown] = useState(0);
  const [chosen, setChosen] = useState<string | null>(null);
  const source = map.diagrams[shown] ?? map.diagrams[0];
  const [diagram, problem] = useMemo((): [Diagram | null, string] => {
    try {
      return [source ? readDiagram(source.text) : null, ''];
    } catch (err) {
      return [null, (err as Error).message];
    }
  }, [source]);
  const blocks = useMemo(() => new Map(map.blocks.map((block) => [block.id, block])), [map]);
  const { notes, tones, undecided } = useMemo(() => blockNotes(map), [map]);

  if (!source) return <p className="text-sm text-gray-500">The specification has no block diagram. A flowchart in a file such as specifications/architectural/block-diagram.mmd is drawn here once the manifest lists it.</p>;
  if (!diagram) return <p role="alert" className="text-sm text-error">{source.path}: {problem}</p>;

  const names = new Map([...diagram.nodes, ...diagram.groups].map((item) => [item.id, item.text]));
  const block = chosen === null ? undefined : blocks.get(chosen);
  const inBlocks = new Set(map.blocks.flatMap((item) => item.requirements));
  const nowhere = Object.keys(map.items).filter((id) => map.items[id].kind === 'requirement' && !inBlocks.has(id));
  const strangers = map.blocks.filter((item) => map.diagrams.length === 1 && !names.has(item.id)).map((item) => item.id);
  const beside = diagram.edges.filter((edge) => edge.from === chosen || edge.to === chosen).map((edge) => ({
    other: edge.from === chosen ? edge.to : edge.from,
    how: edge.back && edge.forth ? 'both ways' : edge.from === chosen ? 'gives to' : 'gets from',
    text: edge.text,
  }));
  return (
    <>
      {map.diagrams.length > 1 && (
        <select aria-label="Diagram" value={shown} onChange={(e) => { setShown(Number(e.target.value)); setChosen(null); }} className="mb-4 rounded-lg border border-surface-overlay bg-surface-card px-3 py-1.5 text-sm">
          {map.diagrams.map((item, index) => <option key={item.path} value={index}>{item.title}</option>)}
        </select>
      )}
      <Beside picture={<DiagramView diagram={diagram} notes={notes} tones={tones} chosen={chosen} onChoose={(id) => setChosen(id === chosen ? null : id)} label={source.title} />}>
        {chosen === null ? (
          <>
            <p>Choose a block to see what it has to do, what it rests on and which files it has. Orange means that a decision behind it is open.</p>
            <Part title="Drawn from"><FileLink path={source.path} onOpenFile={onOpenFile} /></Part>
            {map.blocks.length === 0 && <p className="text-gray-500">The specification does not say yet which requirement belongs to which block. That stands in {COMPONENTS}.</p>}
            {strangers.length > 0 && <p className="text-warning">{strangers.join(', ')}: in {COMPONENTS} and not in the diagram.</p>}
            {map.blocks.length > 0 && nowhere.length > 0 && (
              <details>
                <summary className="cursor-pointer text-gray-500 hover:text-gray-200">{count(nowhere.length, 'requirement')} in no block, such as those about experiments</summary>
                <div className="mt-3"><Items map={map} ids={nowhere} onItem={onItem} /></div>
              </details>
            )}
          </>
        ) : (
          <>
            <div>
              <h2 className="font-serif text-xl text-gray-100">{names.get(chosen)?.replace('\n', ' ')}</h2>
              {block ? <p className="mt-1">{block.does}</p> : <p className="mt-1 text-gray-500">The specification does not say which requirements belong to it.</p>}
              {block?.source === 'proposed' && <p className="mt-1 text-xs text-warning">Proposed. Nobody has checked this entry yet.</p>}
            </div>
            {beside.length > 0 && (
              <Part title="Connected with">
                <ul>
                  {beside.map(({ other, how, text }, index) => (
                    <li key={index}>
                      <span className="text-gray-500">{how} </span>
                      <button onClick={() => setChosen(other)} className="hover:underline">{names.get(other) ?? other}</button>
                      {text && <span className="text-gray-500">, {text}</span>}
                    </li>
                  ))}
                </ul>
              </Part>
            )}
            {undecided[chosen]?.length > 0 && <Part title="Open decisions behind it"><Items map={map} ids={undecided[chosen]} onItem={onItem} /></Part>}
            {block && (
              <>
                <Part title="Files">
                  {block.found.length > 0 ? block.found.map((file) => <FileLink key={file} path={file} onOpenFile={onOpenFile} />)
                    : <p className="text-gray-500">{block.files.length ? `None yet. Looked for ${block.files.join(' and ')}.` : 'The entry names none.'}</p>}
                </Part>
                <Part title={`What it has to do, ${count(block.requirements.length, 'requirement')}`}><Items map={map} ids={block.requirements} onItem={onItem} /></Part>
              </>
            )}
            <p className="flex gap-4">
              <button onClick={() => onAsk(`About the block "${names.get(chosen)}" of the design: `)} className={QUIET}>Ask about it</button>
              <button onClick={() => onOpenFile(COMPONENTS)} className={QUIET}>Change its entry</button>
            </p>
          </>
        )}
      </Beside>
    </>
  );
}
