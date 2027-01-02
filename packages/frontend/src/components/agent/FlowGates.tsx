'use client';

import { Check, ChevronRight } from 'lucide-react';
import { clsx } from 'clsx';
import { currentGate, gateName, stateOf } from '@/lib/agentChat/gates';
import type { FlowGate, GateBoard } from '@/lib/agentChat/types';

export function GateMark({ gate, number, now }: { gate: FlowGate; number: number; now: boolean }) {
  return (
    <span className={clsx(
      'flex min-w-3 flex-shrink-0 items-center text-sm tabular-nums',
      gate.open ? 'text-success' : now ? 'font-semibold text-gray-100' : 'text-gray-500',
    )}>
      {gate.open ? <Check size={14} aria-label={`${number}, complete`} /> : number}
    </span>
  );
}

/** The way through the gates, above the chat. A click opens the gate with everything it needs. */
export function FlowGates({ board, onShow }: { board: GateBoard | null; onShow: (gate: string) => void }) {
  if (!board?.in_force) return null;
  const now = currentGate(board.gates);
  return (
    <div className="flex-shrink-0 overflow-x-auto border-b border-surface-overlay px-3 pb-1.5">
      <ol className="flex min-w-max items-center" aria-label="Gates of the chip flow">
        {board.gates.map((gate, index) => (
          <li key={gate.id} className="flex items-center">
            {index > 0 && <ChevronRight size={13} className="mx-1 flex-shrink-0 text-gray-700" />}
            <button
              onClick={() => onShow(gate.id)}
              title={gate.title}
              aria-current={gate === now ? 'step' : undefined}
              className="flex items-center gap-1 whitespace-nowrap rounded-lg px-1.5 py-1 text-left text-sm hover:bg-surface-elevated"
            >
              <GateMark gate={gate} number={index + 1} now={gate === now} />
              <span>
                <span className={gate === now ? 'font-semibold text-gray-100' : gate.open ? 'text-gray-300' : 'text-gray-500'}>{gateName(gate)}</span>
                {gate === now && (
                  <span className={clsx('ml-2', gate.state === 'needs a person' || gate.state === 'sent back' ? 'text-warning' : 'text-gray-500')}>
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
