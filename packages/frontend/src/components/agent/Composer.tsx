'use client';

import { useEffect, useRef, useState } from 'react';
import { ArrowUp, FileText, Slash, Square } from 'lucide-react';
import { clsx } from 'clsx';
import { AttachmentBar, AttachmentButton, type LocalAttachment } from '@/components/chat/AttachmentBar';
import { agentChatApi } from '@/lib/agentChat/api';
import type { ChatState } from '@/lib/agentChat/types';

export const MODES: Record<string, { label: string; about: string }> = {
  default: { label: 'Ask first', about: 'Reading is free. Every change and command is asked.' },
  'accept-edits': { label: 'Edit freely', about: 'Changes of files go through. Commands are asked.' },
  auto: { label: 'Auto', about: 'Changes and commands that only read go through. Other commands are asked.' },
  plan: { label: 'Plan only', about: 'The agent reads and writes a plan. It cannot change anything.' },
  bypass: { label: 'Ask nothing', about: 'Everything goes through without a question. There is no sandbox on Windows.' },
};

interface Suggestion {
  value: string;
  about?: string;
}

interface ComposerProps {
  chat: string | null;
  state: ChatState | null;
  text: string;
  onText: (text: string) => void;
  onSend: (text: string, how: 'steer' | 'queue') => void;
  onStop: () => void;
  onSettings: (change: { mode?: string; model?: string }) => void;
}

/** The word under the cursor when it starts a command or names a file. */
function asked(text: string, at: number): { sign: '/' | '@'; word: string; start: number } | null {
  const before = text.slice(0, at);
  const command = /^\/(\S*)$/.exec(before);
  if (command) return { sign: '/', word: command[1], start: 0 };
  const file = /(?:^|\s)@(\S*)$/.exec(before);
  return file ? { sign: '@', word: file[1], start: at - file[1].length - 1 } : null;
}

export function Composer({ chat, state, text, onText, onSend, onStop, onSettings }: ComposerProps) {
  const box = useRef<HTMLTextAreaElement>(null);
  const [attached, setAttached] = useState<LocalAttachment[]>([]);
  const [found, setFound] = useState<Suggestion[]>([]);
  const [chosen, setChosen] = useState(0);
  const [at, setAt] = useState(0);
  const [commands, setCommands] = useState<Record<string, string> | null>(null);
  const busy = state?.busy ?? false;
  const menu = asked(text, at);
  const sign = menu?.sign;
  const word = menu?.word ?? '';

  useEffect(() => { setCommands(null); box.current?.focus(); }, [chat]);

  useEffect(() => {
    const field = box.current;
    if (!field) return;
    field.style.height = 'auto';
    field.style.height = `${Math.min(field.scrollHeight, 240)}px`;
  }, [text]);

  useEffect(() => {
    let left = false;
    setChosen(0);
    if (!chat || !sign) {
      setFound([]);
      return;
    }
    const look = async () => {
      if (sign === '@') {
        const files = await agentChatApi.files(chat, word);
        if (!left) setFound(files.map((value) => ({ value })));
        return;
      }
      const known = commands ?? await agentChatApi.commands(chat);
      if (left) return;
      setCommands(known);
      const names = Object.keys(known).filter((name) => name.slice(1).includes(word.toLowerCase()));
      names.sort((a, b) => Number(b.startsWith(`/${word}`)) - Number(a.startsWith(`/${word}`)) || a.localeCompare(b));
      setFound(names.map((value) => ({ value, about: known[value] })));
    };
    const soon = setTimeout(() => { look().catch(() => setFound([])); }, sign === '@' ? 120 : 0);
    return () => { left = true; clearTimeout(soon); };
  }, [chat, sign, word, commands]);

  const take = (item: Suggestion) => {
    if (!menu) return;
    const put = menu.sign === '@' ? `@${item.value} ` : `${item.value} `;
    const next = text.slice(0, menu.start) + put + text.slice(at);
    const cursor = menu.start + put.length;
    onText(next);
    setAt(cursor);
    setFound([]);
    requestAnimationFrame(() => {
      box.current?.focus();
      box.current?.setSelectionRange(cursor, cursor);
    });
  };

  const send = (how: 'steer' | 'queue') => {
    if (!text.trim()) return;
    const files = attached.map((file) => `\n\n---\nAttached file: ${file.name}\n\`\`\`\n${file.content}\n\`\`\``);
    onSend(text.trim() + files.join(''), how);
    setAttached([]);
    setFound([]);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (found.length > 0) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        const step = e.key === 'ArrowDown' ? 1 : -1;
        setChosen((now) => (now + step + found.length) % found.length);
        return;
      }
      // A command that is typed in full is sent with Enter, not completed again.
      if (e.key === 'Tab' || (e.key === 'Enter' && !e.shiftKey && found[chosen].value !== text.trim())) {
        e.preventDefault();
        take(found[chosen]);
        return;
      }
      if (e.key === 'Escape') {
        setFound([]);
        return;
      }
    }
    if (e.key === 'Escape' && busy) onStop();
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      send(e.ctrlKey || e.metaKey ? 'queue' : 'steer');
    }
  };

  return (
    <div className="relative">
      {found.length > 0 && (
        <ul role="listbox" aria-label="Suggestions" className="absolute bottom-full left-0 right-0 z-20 mb-1.5 max-h-64 overflow-y-auto rounded-xl border border-surface-overlay bg-surface-card p-1.5 shadow-xl">
          {found.map((item, index) => (
            <li
              key={item.value}
              role="option"
              aria-selected={index === chosen}
              ref={index === chosen ? (row) => { row?.scrollIntoView({ block: 'nearest' }); } : undefined}
              onMouseDown={(e) => { e.preventDefault(); take(item); }}
              className={clsx('flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-sm', index === chosen ? 'bg-surface-elevated text-gray-100' : 'text-gray-400')}
            >
              {sign === '@' ? <FileText size={11} className="flex-shrink-0" /> : <Slash size={11} className="flex-shrink-0" />}
              <span className="flex-shrink-0">{item.value.replace(/^\//, '')}</span>
              {item.about && <span className="truncate text-gray-600">{item.about}</span>}
            </li>
          ))}
        </ul>
      )}
      <AttachmentBar attachments={attached} onRemove={(id) => setAttached((prev) => prev.filter((a) => a.id !== id))} />
      <div
        onClick={(e) => { if (e.target instanceof HTMLDivElement) box.current?.focus(); }}
        className="cursor-text rounded-2xl border border-surface-overlay bg-surface-card shadow-card focus-within:border-gray-700"
      >
        <textarea
          ref={box}
          rows={1}
          value={text}
          aria-label="Message to the agent"
          onChange={(e) => { onText(e.target.value); setAt(e.target.selectionStart); }}
          onSelect={(e) => setAt(e.currentTarget.selectionStart)}
          onKeyDown={onKeyDown}
          placeholder={busy ? 'Tell Nailong something while it works' : 'Describe a task. Type / for commands, @ for files'}
          className="block w-full resize-none bg-transparent px-4 pb-2 pt-3.5 text-base text-gray-100 placeholder:text-gray-600 focus:outline-none"
        />
        <div className="flex items-center gap-1 px-2.5 pb-2.5">
          <AttachmentButton onAdd={(file) => setAttached((prev) => [...prev, file])} />
          <ModePicker state={state} onSettings={onSettings} />
          <ModelPicker state={state} busy={busy} onSettings={onSettings} />
          <span className="ml-auto flex items-center gap-2">
            {busy && text.trim() && (
              <button onClick={() => send('queue')} title="Send it when the agent is done (Ctrl+Enter)" className="rounded-lg px-2.5 py-1.5 text-sm text-gray-400 hover:bg-surface-elevated hover:text-gray-100">
                Send after this
              </button>
            )}
            {busy && (
              <button onClick={onStop} title="Stop (Esc)" aria-label="Stop" className="flex h-8 w-8 items-center justify-center rounded-full bg-gray-100 text-surface hover:opacity-85">
                <Square size={12} fill="currentColor" />
              </button>
            )}
            {(!busy || text.trim()) && (
              <button
                onClick={() => send('steer')}
                disabled={!text.trim()}
                title={busy ? 'Tell it at its next step (Enter)' : 'Send (Enter)'}
                aria-label="Send"
                className="flex h-8 w-8 items-center justify-center rounded-full bg-accent text-on-accent hover:bg-accent-hover disabled:bg-surface-elevated disabled:text-gray-700"
              >
                <ArrowUp size={15} />
              </button>
            )}
          </span>
        </div>
      </div>
    </div>
  );
}

function ModePicker({ state, onSettings }: Pick<ComposerProps, 'state' | 'onSettings'>) {
  const mode = state?.mode;
  if (!mode) return null;
  const choose = (next: string) => {
    if (next === 'bypass' && !window.confirm('The agent will then change files and run any command on this computer without asking. Continue?')) return;
    onSettings({ mode: next });
  };
  return (
    <select
      value={mode}
      onChange={(e) => choose(e.target.value)}
      aria-label="What the agent may do without asking"
      title={MODES[mode]?.about}
      className={clsx(
        'cursor-pointer rounded-lg bg-transparent px-1.5 py-1.5 text-sm hover:bg-surface-elevated',
        mode === 'bypass' ? 'text-error' : mode === 'plan' ? 'text-accent' : 'text-gray-400',
      )}
    >
      {(state.modes ?? [mode]).map((name) => (
        <option key={name} value={name} title={MODES[name]?.about}>{MODES[name]?.label ?? name}</option>
      ))}
    </select>
  );
}

function ModelPicker({ state, busy, onSettings }: Pick<ComposerProps, 'state' | 'onSettings'> & { busy: boolean }) {
  const [name, setName] = useState('');
  const model = state?.model ?? '';
  useEffect(() => { setName(model); }, [model]);
  if (!model) return null;
  const set = () => {
    const next = name.trim();
    if (next && next !== model) onSettings({ model: next });
    else setName(model);
  };
  return (
    <>
      <input
        value={name}
        list="agent-models"
        disabled={busy}
        aria-label="Model"
        title="The model. Type another name, or pick one from the settings of nailong."
        onChange={(e) => setName(e.target.value)}
        onFocus={(e) => e.target.select()}
        onBlur={set}
        onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }}
        className="w-56 min-w-0 truncate rounded-lg bg-transparent px-2 py-1.5 text-sm text-gray-500 hover:bg-surface-elevated focus:bg-surface-elevated focus:text-gray-200 focus:outline-none disabled:opacity-60"
      />
      <datalist id="agent-models">{state?.models?.map((item) => <option key={item} value={item} />)}</datalist>
    </>
  );
}
