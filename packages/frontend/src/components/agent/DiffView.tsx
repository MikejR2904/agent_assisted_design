'use client';

import { useMemo, useState } from 'react';
import { clsx } from 'clsx';

interface DiffLine {
  sign: '+' | '-' | ' ' | '@';
  text: string;
  /** The line in the new file, or in the old one for a line that was removed. */
  number: number | null;
}

export function parseDiff(diff: string): DiffLine[] {
  let old = 0;
  let now = 0;
  if (!diff) return [];
  return diff.split('\n').map((line) => {
    const start = /^@@ -(\d+)(?:,\d+)? \+(\d+)/.exec(line);
    if (start) {
      old = Number(start[1]);
      now = Number(start[2]);
      return { sign: '@', text: line, number: null };
    }
    const text = line.slice(1);
    if (line.startsWith('+')) return { sign: '+', text, number: now++ };
    if (line.startsWith('-')) return { sign: '-', text, number: old++ };
    old += 1;
    return { sign: ' ', text, number: now++ };
  });
}

interface DiffViewProps {
  diff: string;
  leftOut?: number;
  /** With this a line can be clicked to write a comment on it. */
  onComment?: (line: number, code: string, text: string) => void;
}

export function DiffView({ diff, leftOut = 0, onComment }: DiffViewProps) {
  const lines = useMemo(() => parseDiff(diff), [diff]);
  const [open, setOpen] = useState<number | null>(null);
  const [text, setText] = useState('');

  const add = (line: DiffLine) => {
    if (text.trim() && line.number !== null) onComment?.(line.number, line.text, text.trim());
    setOpen(null);
    setText('');
  };

  return (
    <div className="overflow-x-auto bg-surface font-mono text-xs leading-[1.6]">
      <div className="min-w-max">
        {lines.map((line, index) => index === 0 && line.sign === '@' ? null : (
          <div key={index}>
            <div
              onClick={onComment && line.number !== null ? () => { setOpen(index); setText(''); } : undefined}
              title={onComment && line.number !== null ? 'Comment on this line' : undefined}
              className={clsx(
                'flex whitespace-pre pr-3',
                line.sign === '+' && 'bg-success/15 text-gray-100',
                line.sign === '-' && 'bg-error/15 text-gray-100',
                line.sign === '@' && 'py-0.5 text-gray-600',
                line.sign === ' ' && 'text-gray-500',
                onComment && line.number !== null && 'cursor-pointer hover:bg-surface-overlay',
              )}
            >
              <span className="w-10 flex-shrink-0 pr-2 text-right text-gray-600 select-none">{line.number ?? ''}</span>
              <span className="w-3 flex-shrink-0 select-none">{line.sign === '@' ? '' : line.sign}</span>
              <span>{line.text}</span>
            </div>
            {open === index && (
              <div className="sticky left-0 max-w-xl p-2">
                <textarea
                  autoFocus
                  rows={2}
                  value={text}
                  aria-label="Comment on this line"
                  onChange={(e) => setText(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Escape') setOpen(null);
                    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); add(line); }
                  }}
                  placeholder="What should change here? Enter adds the comment."
                  className="w-full resize-none rounded border border-accent/50 bg-surface-elevated px-2 py-1.5 text-gray-200 focus:outline-none"
                />
              </div>
            )}
          </div>
        ))}
        {leftOut > 0 && <p className="px-3 py-1 text-gray-600">{leftOut} more lines are not shown.</p>}
      </div>
    </div>
  );
}
