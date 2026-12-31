'use client';

import { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import { agentChatApi } from '@/lib/agentChat/api';
import type { Found } from '@/lib/agentChat/types';

const WAIT_MS = 250;

/** Finds words in what was said in every chat, also in those this browser does not list. */
export function ChatSearch({ workspaces, nameOf, onOpen, onClose }: {
  workspaces: string[];
  nameOf: (workspace: string) => string;
  onOpen: (chat: Found) => void;
  onClose: () => void;
}) {
  const [asked, setAsked] = useState('');
  const [found, setFound] = useState<Found[] | null>(null);
  const [problem, setProblem] = useState('');
  const [at, setAt] = useState(0);
  const all = workspaces.join('\n');

  useEffect(() => {
    setAt(0);
    if (asked.trim().length < 2) { setFound(null); setProblem(''); return; }
    let left = false;
    const timer = setTimeout(() => {
      agentChatApi.search(asked, all.split('\n'))
        .then((chats) => { if (!left) { setFound(chats); setProblem(''); } })
        .catch((err: Error) => { if (!left) setProblem(err.message); });
    }, WAIT_MS);
    return () => { left = true; clearTimeout(timer); };
  }, [asked, all]);

  const open = (chat: Found | undefined) => { if (chat) { onOpen(chat); onClose(); } };
  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') onClose();
    else if (e.key === 'Enter') { e.preventDefault(); open(found?.[at]); }
    else if (e.key === 'ArrowDown') { e.preventDefault(); setAt(Math.min(at + 1, (found?.length ?? 1) - 1)); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setAt(Math.max(at - 1, 0)); }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/30 px-4 pt-[12vh]" onClick={onClose}>
      <div role="dialog" aria-label="Search all chats" className="w-full max-w-2xl overflow-hidden rounded-xl border border-surface-overlay bg-surface-card shadow-float" onClick={(e) => e.stopPropagation()} onKeyDown={onKey}>
        <div className="flex items-center gap-3 border-b border-surface-overlay px-4 py-3">
          <Search size={16} className="flex-shrink-0 text-gray-500" />
          <input autoFocus value={asked} onChange={(e) => setAsked(e.target.value)} aria-label="Search all chats" placeholder="Search what was said in every chat" className="flex-1 bg-transparent text-base text-gray-100 placeholder:text-gray-600 focus:outline-none" />
        </div>
        <div className="max-h-[60vh] overflow-y-auto p-1.5 text-sm">
          {problem && <p role="alert" className="p-3 text-error">{problem}</p>}
          {found?.length === 0 && <p className="p-3 text-gray-500">Nobody said this in a chat.</p>}
          {found?.map((chat, index) => (
            <button key={`${chat.workspace} ${chat.id}`} onClick={() => open(chat)} onMouseEnter={() => setAt(index)} className={`block w-full rounded-lg px-3 py-2 text-left ${index === at ? 'bg-surface-elevated' : ''}`}>
              <span className="flex gap-3">
                <span className="min-w-0 flex-1 truncate text-gray-100">{chat.title}</span>
                <span className="flex-shrink-0 text-xs text-gray-500">{nameOf(chat.workspace)}, {new Date(chat.at).toLocaleDateString()}</span>
              </span>
              {chat.places.map((place) => (
                <span key={place.seq} className="mt-0.5 block truncate text-gray-500">{place.who === 'you' ? 'You' : 'Nailong'}: <Marked text={place.text} words={asked} /></span>
              ))}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

function Marked({ text, words }: { text: string; words: string }) {
  const asked = words.toLowerCase().split(/\s+/).filter(Boolean);
  const each = asked.map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  return <>{text.split(new RegExp(`(${each.join('|')})`, 'gi')).map((part, index) => (
    asked.includes(part.toLowerCase()) ? <mark key={index} className="rounded-sm bg-accent/30 text-gray-100">{part}</mark> : part
  ))}</>;
}
