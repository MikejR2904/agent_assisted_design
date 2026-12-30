'use client';

import { Check } from 'lucide-react';
import { clsx } from 'clsx';
import { currentGate, gateName, stateOf } from '@/lib/agentChat/gates';
import type { FlowGate, GateBoard } from '@/lib/agentChat/types';

export function GateMark({ gate, number, now }: { gate: FlowGate; number: number; now: boolean }) {
  return (
    <span className={clsx(
      'flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-full text-xs',
      gate.open ? 'bg-success/15 text-success' : now ? 'bg-accent text-on-accent' : 'border border-surface-overlay text-gray-500',
    )}>
      {gate.open ? <Check size={13} aria-label="open" /> : number}
    </span>
  );
}

/** The way through the gates, above the chat. A click opens the gate with everything it needs. */
export function FlowGates({ board, onShow }: { board: GateBoard | null; onShow: (gate: string) => void }) {
  if (!board?.in_force) return null;
  const now = currentGate(board.gates);
  return (
    <div className="flex-shrink-0 overflow-x-auto border-b border-surface-overlay px-4 pb-2">
      <ol className="mx-auto flex min-w-max max-w-5xl items-center" aria-label="Gates of the chip flow">
        {board.gates.map((gate, index) => (
          <li key={gate.id} className={clsx('flex items-center', index > 0 && 'flex-1')}>
            {index > 0 && <span className={clsx('mx-1 h-px min-w-3 flex-1', board.gates[index - 1].open ? 'bg-success/50' : 'bg-surface-overlay')} />}
            <button
              onClick={() => onShow(gate.id)}
              title={gate.title}
              aria-current={gate === now ? 'step' : undefined}
              className="flex items-center gap-2 whitespace-nowrap rounded-lg px-2 py-1 text-left hover:bg-surface-elevated"
            >
              <GateMark gate={gate} number={index + 1} now={gate === now} />
              <span>
                <span className={clsx('block text-sm leading-tight', gate === now || gate.open ? 'text-gray-100' : 'text-gray-500')}>{gateName(gate)}</span>
                {gate === now && (
                  <span className={clsx('block text-xs leading-tight', gate.state === 'needs a person' || gate.state === 'sent back' ? 'text-warning' : 'text-gray-500')}>
                    {stateOf(gate, board.gates)}
                  </span>
                )}
              </span>
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}
