'use client';

import { useState } from 'react';

/** Asks which files the copy of a chat works on, before it is made. */
export function ForkDialog({ before, onFork, onClose }: {
  before: boolean;
  onFork: (ownFiles: boolean) => Promise<void>;
  onClose: () => void;
}) {
  const [working, setWorking] = useState(false);
  const fork = (ownFiles: boolean) => { setWorking(true); void onFork(ownFiles).then(onClose); };
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30" onClick={onClose} onKeyDown={(e) => { if (e.key === 'Escape') onClose(); }}>
      <div role="dialog" aria-label="Fork this chat" className="w-full max-w-md rounded-xl border border-surface-overlay bg-surface-raised p-5 shadow-float" onClick={(e) => e.stopPropagation()}>
        <h2 className="font-serif text-xl text-gray-100">{before ? 'Fork from before this message' : 'Fork this chat'}</h2>
        <p className="mt-1 text-sm text-gray-500">The conversation is copied. This chat stays as it is.</p>
        <div className="mt-4 space-y-2 text-sm">
          <button autoFocus disabled={working} onClick={() => fork(true)} className="block w-full rounded-xl border border-surface-overlay bg-surface-card px-4 py-3 text-left hover:bg-surface-elevated disabled:opacity-50">
            <span className="block text-gray-100">With its own files</span>
            <span className="block text-gray-500">It works in a copy of the folder{before ? ', as it was before the message' : ''}. Both chats can work at the same time, and you keep one of them later.</span>
          </button>
          <button disabled={working} onClick={() => fork(false)} className="block w-full rounded-xl border border-surface-overlay bg-surface-card px-4 py-3 text-left hover:bg-surface-elevated disabled:opacity-50">
            <span className="block text-gray-100">In the same folder</span>
            <span className="block text-gray-500">To ask something else. Both chats see the same files, as they are now.</span>
          </button>
        </div>
        <button onClick={onClose} className="mt-3 text-sm text-gray-500 hover:text-gray-100">{working ? 'Copying' : 'Cancel'}</button>
      </div>
    </div>
  );
}
