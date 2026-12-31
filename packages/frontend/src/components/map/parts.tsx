'use client';

import { clsx } from 'clsx';
import type { DesignMap } from '@/lib/agentChat/types';

/** The picture, and beside it what is known about the block that was chosen. Below it when the picture is wide. */
export function Beside({ picture, wide = false, children }: { picture: React.ReactNode; wide?: boolean; children: React.ReactNode }) {
  return (
    <div className={clsx('grid items-start gap-8', !wide && 'lg:grid-cols-[minmax(0,1fr)_20rem]')}>
      <div className="min-w-0">{picture}</div>
      <aside className="min-w-0 space-y-5 text-sm text-gray-300">{children}</aside>
    </div>
  );
}

export function Part({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h3 className="text-xs text-gray-500">{title}</h3>
      <div className="mt-1">{children}</div>
    </section>
  );
}

/** Items of the specification, each with what it says. A click shows what it needs and what needs it. */
export function Items({ map, ids, onItem }: { map: DesignMap; ids: string[]; onItem: (id: string) => void }) {
  return (
    <ul className="space-y-2">
      {ids.map((id) => {
        const item = map.items[id];
        return (
          <li key={id}>
            {item ? (
              <button onClick={() => onItem(id)} className="block w-full rounded-md text-left hover:bg-surface-raised">
                <span className="font-mono text-xs text-gray-500">{id}</span>
                {item.state === 'open' && <span className="ml-2 text-xs text-warning">open</span>}
                <span className="block text-gray-300">{item.text}</span>
              </button>
            ) : <span className="text-error">{id} is nowhere in the specification</span>}
          </li>
        );
      })}
    </ul>
  );
}

export function FileLink({ path, onOpenFile }: { path: string; onOpenFile: (path: string) => void }) {
  return <button onClick={() => onOpenFile(path)} className="block max-w-full break-all text-left font-mono text-xs text-gray-300 underline decoration-surface-overlay underline-offset-2 hover:text-gray-100">{path}</button>;
}
