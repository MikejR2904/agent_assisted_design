'use client';

import { useState } from 'react';
import { Check, ChevronsUpDown } from 'lucide-react';
import { EXPERIMENTAL_CONDITIONS } from '@agent_design/shared/constants';
import type { ExperimentalCondition } from '@agent_design/shared/types';
import { clsx } from 'clsx';

interface SideMenuProps {
  condition: ExperimentalCondition;
  onCondition: (condition: ExperimentalCondition) => void;
  /** What else the menu opens, in order. */
  entries: Array<{ label: string; onClick: () => void }>;
}

/** At the foot of the sidebar: the condition of the experiment, and everything that is needed rarely. */
export function SideMenu({ condition, onCondition, entries }: SideMenuProps) {
  const [open, setOpen] = useState(false);
  const run = (action: () => void) => () => { setOpen(false); action(); };
  return (
    <div className="relative border-t border-surface-overlay p-2" onKeyDown={(e) => { if (e.key === 'Escape') setOpen(false); }}>
      {open && (
        <>
          <div className="fixed inset-0 z-20" onClick={() => setOpen(false)} />
          <div className="absolute bottom-full left-2 right-2 z-30 mb-1 rounded-xl border border-surface-overlay bg-surface-card p-1.5 text-sm shadow-float">
            {entries.map((entry) => (
              <button key={entry.label} onClick={run(entry.onClick)} className="block w-full rounded-lg px-2.5 py-1.5 text-left text-gray-300 hover:bg-surface-elevated">
                {entry.label}
              </button>
            ))}
            <p className="mt-1.5 border-t border-surface-overlay px-2.5 pb-1 pt-2.5 text-xs text-gray-500">Condition of the experiment</p>
            {Object.values(EXPERIMENTAL_CONDITIONS).map((item) => (
              <button
                key={item.id}
                onClick={run(() => onCondition(item.id as ExperimentalCondition))}
                title={item.description}
                aria-pressed={item.id === condition}
                className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-left text-gray-300 hover:bg-surface-elevated"
              >
                {item.label}
                {item.id === condition && <Check size={14} className="text-accent" />}
              </button>
            ))}
          </div>
        </>
      )}
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className={clsx('flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left hover:bg-surface-elevated', open && 'bg-surface-elevated')}
      >
        <span className="min-w-0 flex-1">
          <span className="block text-sm text-gray-200">Menu</span>
          <span className="block truncate text-xs text-gray-500">{EXPERIMENTAL_CONDITIONS[condition].label}</span>
        </span>
        <ChevronsUpDown size={14} className="text-gray-500" />
      </button>
    </div>
  );
}
