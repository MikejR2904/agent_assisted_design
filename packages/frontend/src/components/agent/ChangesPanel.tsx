'use client';

import { useCallback, useEffect, useState } from 'react';
import { ChevronRight, MessageSquarePlus, RefreshCw, Undo2, X } from 'lucide-react';
import { clsx } from 'clsx';
import type { AgentChat } from '@/hooks/useAgentChat';
import { agentChatApi } from '@/lib/agentChat/api';
import type { FileChange } from '@/lib/agentChat/types';
import { DiffView } from './DiffView';

interface Comment {
  path: string;
  line: number;
  code: string;
  text: string;
}

const asMessage = (comments: Comment[]) => [
  'I reviewed your changes. Please go through these comments:',
  ...comments.map((c) => `- ${c.path}:${c.line} \`${c.code.trim()}\`\n  ${c.text}`),
].join('\n');

/** Everything this chat changed, to be read, commented on and put back file by file. */
export function ChangesPanel({ chat, onSend, onOpenFile }: {
  chat: AgentChat;
  onSend: (text: string) => void;
  onOpenFile: (path: string) => void;
}) {
  const { id, view, attempt } = chat;
  const busy = view.state?.busy ?? false;
  const [files, setFiles] = useState<FileChange[] | null>(null);
  const [closed, setClosed] = useState<Set<string>>(new Set());
  const [comments, setComments] = useState<Comment[]>([]);

  useEffect(() => { setFiles(null); setComments([]); }, [id]);

  const load = useCallback(() => {
    void attempt(async (name) => setFiles(await agentChatApi.changes(name)));
  }, [attempt]);

  const ready = view.state !== null && !busy;
  useEffect(() => { if (ready) load(); }, [ready, view.filesVersion, load]);

  const toggle = (path: string) => setClosed((prev) => {
    const next = new Set(prev);
    if (!next.delete(path)) next.add(path);
    return next;
  });

  const revert = (path: string) => {
    if (!window.confirm(`Put ${path} back to what it was before this chat?`)) return;
    void attempt((name) => agentChatApi.revert(name, path)).then((ok) => { if (ok) load(); });
  };

  const added = files?.reduce((sum, file) => sum + file.added, 0) ?? 0;
  const removed = files?.reduce((sum, file) => sum + file.removed, 0) ?? 0;

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-3 px-4 py-2 text-sm text-gray-400">
        <span>{files?.length ?? 0} changed {files?.length === 1 ? 'file' : 'files'} since this chat began</span>
        <span className="text-success">+{added}</span>
        <span className="text-error">-{removed}</span>
        {busy && <span className="text-warning">The agent works. The list follows when it is done.</span>}
        <button onClick={load} disabled={!ready} title="Reload" aria-label="Reload" className="ml-auto text-gray-500 hover:text-accent disabled:opacity-40">
          <RefreshCw size={12} />
        </button>
      </div>
      <div className="flex-1 overflow-y-auto px-4 pb-4">
        {files?.length === 0 && <p className="p-6 text-center text-sm text-gray-600">This chat has not changed a file.</p>}
        {!id && <p className="p-6 text-center text-sm text-gray-600">Start a chat to see what it changes.</p>}
        {files?.map((file) => (
          <section key={file.path} className="mb-3 overflow-hidden rounded-lg border border-surface-overlay">
            <header className="flex items-center gap-2 bg-surface-raised px-2.5 py-1.5 text-sm">
              <button onClick={() => toggle(file.path)} aria-label={`Show or hide ${file.path}`} aria-expanded={!closed.has(file.path)}>
                <ChevronRight size={12} className={clsx('text-gray-600 transition-transform', !closed.has(file.path) && 'rotate-90')} />
              </button>
              <button onClick={() => onOpenFile(file.path)} disabled={file.how === 'deleted'} className="truncate text-gray-300 hover:text-accent">{file.path}</button>
              <span className="text-xs text-gray-600">{file.how}</span>
              <span className="ml-auto text-success">+{file.added}</span>
              <span className="text-error">-{file.removed}</span>
              <button onClick={() => revert(file.path)} disabled={!ready} title="Put this file back" aria-label={`Put ${file.path} back`} className="text-gray-600 hover:text-error disabled:opacity-40">
                <Undo2 size={12} />
              </button>
            </header>
            {!closed.has(file.path) && (file.diff
              ? <DiffView diff={file.diff} leftOut={file.left_out} onComment={(line, code, text) => setComments((prev) => [...prev, { path: file.path, line, code, text }])} />
              : <p className="px-3 py-2 text-sm text-gray-600">This file is not text or is empty.</p>)}
          </section>
        ))}
      </div>
      {comments.length > 0 && (
        <div className="border-t border-surface-overlay bg-surface-raised p-3 text-sm">
          <ul className="mb-2 max-h-32 space-y-1 overflow-y-auto">
            {comments.map((item, index) => (
              <li key={index} className="flex items-start gap-2 text-gray-300">
                <span className="flex-shrink-0 text-accent">{item.path}:{item.line}</span>
                <span>{item.text}</span>
                <button onClick={() => setComments((prev) => prev.filter((_, i) => i !== index))} aria-label="Remove this comment" className="ml-auto text-gray-600 hover:text-gray-100"><X size={11} /></button>
              </li>
            ))}
          </ul>
          <button
            onClick={() => { onSend(asMessage(comments)); setComments([]); }}
            className="flex items-center gap-1.5 rounded-lg bg-accent px-3 py-1.5 text-on-accent hover:bg-accent-hover"
          >
            <MessageSquarePlus size={12} /> Send {comments.length} {comments.length === 1 ? 'comment' : 'comments'} to the agent
          </button>
        </div>
      )}
    </div>
  );
}
