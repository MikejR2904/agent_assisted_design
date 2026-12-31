'use client';

import { useEffect, useState } from 'react';
import { agentChatApi } from '@/lib/agentChat/api';

interface RewindDialogProps {
  chat: string;
  turn: number;
  onRewind: (files: boolean, conversation: boolean) => void;
  onClose: () => void;
}

const names = (value: unknown): string[] => (Array.isArray(value) ? value.map(String) : []);

/** Shows what going back would do to the files before anything is done. */
export function RewindDialog({ chat, turn, onRewind, onClose }: RewindDialogProps) {
  const [plan, setPlan] = useState<{ restore: string[]; remove: string[] } | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    agentChatApi.planRewind(chat, turn)
      .then((found) => setPlan({ restore: names(found.restore), remove: names(found.delete) }))
      .catch((err: Error) => setError(err.message));
  }, [chat, turn]);

  const touched = plan ? plan.restore.length + plan.remove.length : 0;
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/30"
      onClick={onClose}
      onKeyDown={(e) => { if (e.key === 'Escape') onClose(); }}
    >
      <div role="dialog" aria-label="Go back" className="w-full max-w-md rounded-xl border border-surface-overlay bg-surface-raised p-5 shadow-float" onClick={(e) => e.stopPropagation()}>
        <h2 className="text-sm text-gray-200">Go back to before this message</h2>
        {error && <p className="mt-2 text-sm text-error">{error}</p>}
        {!plan && !error && <p className="mt-2 text-sm text-gray-500">Looking at what changed since then.</p>}
        {plan && touched === 0 && <p className="mt-2 text-sm text-gray-500">No file changed since then.</p>}
        {plan && touched > 0 && (
          <div className="mt-2 max-h-52 overflow-y-auto rounded bg-surface p-2 text-xs">
            {plan.restore.map((path) => <p key={path} className="text-gray-400">put back {path}</p>)}
            {plan.remove.map((path) => <p key={path} className="text-error">remove {path}</p>)}
          </div>
        )}
        <div className="mt-4 flex flex-col gap-2 text-sm">
          <button autoFocus disabled={!plan} onClick={() => onRewind(true, true)} className="rounded-lg bg-accent px-3 py-2 text-on-accent hover:bg-accent-hover disabled:opacity-40">
            Take back the files and the conversation
          </button>
          <button disabled={!plan} onClick={() => onRewind(false, true)} className="rounded-lg border border-surface-overlay px-3 py-2 text-gray-300 hover:border-gray-500 disabled:opacity-40">
            Take back the conversation only
          </button>
          <button disabled={!plan || touched === 0} onClick={() => onRewind(true, false)} className="rounded-lg border border-surface-overlay px-3 py-2 text-gray-300 hover:border-gray-500 disabled:opacity-40">
            Take back the files only
          </button>
          <button onClick={onClose} className="px-3 py-1.5 text-gray-500 hover:text-gray-100">Cancel</button>
        </div>
      </div>
    </div>
  );
}
