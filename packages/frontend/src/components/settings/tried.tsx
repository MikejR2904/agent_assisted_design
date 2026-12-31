'use client';

import { useCallback, useState } from 'react';
import type { Tried } from '@/lib/agentChat/settings';

/** Ask for something that takes a while, and keep the answer or what went wrong. */
export function useTry<Answer>() {
  const [state, setState] = useState<{ working: boolean; answer: Answer | null; problem: string }>({ working: false, answer: null, problem: '' });
  const ask = useCallback(async (work: () => Promise<Answer>) => {
    setState({ working: true, answer: null, problem: '' });
    try {
      setState({ working: false, answer: await work(), problem: '' });
    } catch (err) {
      setState({ working: false, answer: null, problem: (err as Error).message });
    }
  }, []);
  return { ...state, ask };
}

/** The arguments a person typed, or an error that says what is wrong with them. */
export function readArguments(text: string): Record<string, unknown> {
  let found: unknown;
  try {
    found = JSON.parse(text.trim() || '{}');
  } catch {
    throw new Error('The arguments are not valid JSON.');
  }
  if (typeof found !== 'object' || found === null || Array.isArray(found)) throw new Error('Write the arguments as {"name": value}.');
  return found as Record<string, unknown>;
}

export function Outcome({ title, good, output, files = [], problem }: { title: string; good: boolean; output: string; files?: Tried; problem?: string }) {
  return (
    <div role="status" className="space-y-2 rounded-lg bg-surface-raised px-3 py-2.5 text-sm">
      <p className={good ? 'text-success' : 'text-warning'}>{title}</p>
      {(problem || output) && <pre className="max-h-48 overflow-auto whitespace-pre-wrap break-words font-mono text-xs text-gray-300">{problem || output}</pre>}
      {files.map((file) => (
        <p key={file.path} className={file.fits ? 'text-gray-400' : 'text-warning'}>
          {file.how} {file.path}{!file.fits && '. It does not say it writes there, so a chat with gates would put this back.'}
        </p>
      ))}
    </div>
  );
}
