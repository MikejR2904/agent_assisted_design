'use client';

import { useMemo, useState } from 'react';
import { DiagramView } from '@/components/preview/DiagramView';
import type { DesignMap } from '@/lib/agentChat/types';
import { orderDrawing } from '@/lib/diagram/maps';
import { Beside, FileLink, Items, Part } from './parts';

const ORDER = 'specifications/verification/order-of-work.csv';

/** The stages of the work, and which waits for which. */
export function OrderMap({ map, onItem, onOpenFile }: { map: DesignMap; onItem: (id: string) => void; onOpenFile: (path: string) => void }) {
  const [chosen, setChosen] = useState<string | null>(null);
  const drawing = useMemo(() => orderDrawing(map.stages, map.items), [map]);
  if (map.stages.length === 0) return <p className="text-sm text-gray-500">The specification does not say yet in which order the work is done. That stands in {ORDER}, with the columns stage, result and go on only when.</p>;
  const stage = map.stages.find((item) => item.id === chosen);
  const shows = stage ? Object.keys(map.items).filter((id) => map.items[id].tests?.some((test) => stage.tests.includes(test))) : [];
  return (
    <Beside picture={<DiagramView {...drawing} chosen={chosen} onChoose={(id) => setChosen(id === chosen ? null : id)} label="The order of the work" />}>
      {!stage ? (
        <>
          <p>A stage waits for those above it. Nailong does not record yet which stages are finished, so this shows the plan and not the progress.</p>
          <Part title="Drawn from"><FileLink path={ORDER} onOpenFile={onOpenFile} /></Part>
        </>
      ) : (
        <>
          <div>
            <h2 className="font-serif text-xl text-gray-100">{stage.id} {stage.title}</h2>
            <p className="mt-1">{stage.result}</p>
          </div>
          <Part title="Go on only when">{stage.go_on}</Part>
          {stage.decisions.length > 0 && <Part title="Decisions"><Items map={map} ids={stage.decisions} onItem={onItem} /></Part>}
          {stage.tests.length > 0 && <Part title="Tests"><Items map={map} ids={stage.tests} onItem={onItem} /></Part>}
          {shows.length > 0 && (
            <details>
              <summary className="cursor-pointer text-gray-500 hover:text-gray-200">What these tests show, {shows.length} requirements</summary>
              <div className="mt-3"><Items map={map} ids={shows} onItem={onItem} /></div>
            </details>
          )}
        </>
      )}
    </Beside>
  );
}
