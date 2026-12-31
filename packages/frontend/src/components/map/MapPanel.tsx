'use client';

import { useEffect, useState } from 'react';
import { Tabs } from '@/components/shell/Shell';
import { agentChatApi } from '@/lib/agentChat/api';
import type { DesignMap, GateBoard } from '@/lib/agentChat/types';
import { BlocksMap } from './BlocksMap';
import { FlowMap } from './FlowMap';
import { LinksMap } from './LinksMap';
import { OrderMap } from './OrderMap';

type View = 'blocks' | 'flow' | 'order' | 'links';

interface MapPanelProps {
  workspace: string;
  /** Changes whenever files may have changed. */
  version: string;
  board: GateBoard | null;
  onOpenFile: (path: string) => void;
  onGate: (gate: string) => void;
  onAsk: (text: string) => void;
}

/** The design and the way to it as pictures. All of them are drawn from the specification and the gates. */
export function MapPanel({ workspace, version, board, onOpenFile, onGate, onAsk }: MapPanelProps) {
  const [held, setHeld] = useState<{ workspace: string; map: DesignMap | null } | null>(null);
  const [problem, setProblem] = useState('');
  const [view, setView] = useState<View>('blocks');
  const [item, setItem] = useState<string | null>(null);

  useEffect(() => {
    let left = false;
    agentChatApi.map(workspace)
      .then((map) => { if (!left) { setHeld({ workspace, map: map.here ? map : null }); setProblem(''); } })
      .catch((err: Error) => { if (!left) setProblem(err.message); });
    return () => { left = true; };
  }, [workspace, version]);

  const looked = held?.workspace === workspace;
  const map = looked ? held.map : null;
  const shown = looked && !map ? 'flow' : view;
  const showItem = (id: string | null) => { setItem(id); setView('links'); };
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-6xl px-6 pb-12 pt-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="font-serif text-2xl text-gray-100">{map ? `${map.name} ${map.version}` : 'Map'}</h1>
          <div className="max-w-full overflow-x-auto"><Tabs<View>
            shown={shown}
            onShow={setView}
            tabs={[
              ...(looked && !map ? [] : [{ name: 'blocks' as const, label: 'Blocks' }]),
              { name: 'flow', label: 'Chip flow' },
              ...(looked && !map ? [] : [{ name: 'order' as const, label: 'Order of work' }, { name: 'links' as const, label: 'What rests on what' }]),
            ]}
          /></div>
        </div>
        {problem && <p role="alert" className="mt-4 whitespace-pre-wrap rounded-xl bg-error/10 px-4 py-2.5 text-sm text-error">{problem}</p>}
        <div className="mt-6">
          {shown === 'flow' ? (board && <FlowMap board={board} onGate={onGate} onOpenFile={onOpenFile} />)
            : !map ? !problem && <p className="text-sm text-gray-500">Reading the specification</p>
              : shown === 'blocks' ? <BlocksMap map={map} onItem={showItem} onOpenFile={onOpenFile} onAsk={onAsk} />
                : shown === 'order' ? <OrderMap map={map} onItem={showItem} onOpenFile={onOpenFile} />
                  : <LinksMap map={map} chosen={item} onItem={setItem} onOpenFile={onOpenFile} />}
        </div>
      </div>
    </div>
  );
}
