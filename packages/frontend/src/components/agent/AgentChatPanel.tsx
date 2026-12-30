'use client';

import { memo, useEffect, useMemo, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { AlertTriangle, CheckCircle2, Circle, CircleDot, Download, GitFork, History, Loader2, Redo2, X } from 'lucide-react';
import { clsx } from 'clsx';
import type { AgentChat } from '@/hooks/useAgentChat';
import { agentChatApi } from '@/lib/agentChat/api';
import type { TimelineItem, Todo } from '@/lib/agentChat/types';
import { asMarkdown } from '@/lib/agentChat/view';
import { Nailong } from '@/components/shell/Shell';
import { Composer } from './Composer';
import { ForkDialog } from './ForkDialog';
import { RewindDialog } from './RewindDialog';
import { AskCard, QuestionCard, ToolCard } from './Steps';

const CARRY_OUT = 'Carry out the plan you just proposed.';

interface AgentChatPanelProps {
  chat: AgentChat;
  manual: boolean;
  draft: string;
  onDraft: (text: string) => void;
  onSend: (text: string, how?: 'steer' | 'queue') => void;
  onOpenFile: (path: string) => void;
  /** Goes on in a copy of this chat, up to before a message or as it is now. */
  onFork: (ownFiles: boolean, before?: { turn: number; text: string }) => Promise<void>;
  /** What is shown before the first message. */
  start: React.ReactNode;
}

export function AgentChatPanel({ chat, manual, draft, onDraft, onSend, onOpenFile, onFork, start }: AgentChatPanelProps) {
  const { id, view, problem, connected, attempt, dismissProblem } = chat;
  const { items, state } = view;
  const busy = state?.busy ?? false;
  const [back, setBack] = useState<Extract<TimelineItem, { kind: 'user' }> | null>(null);
  // Null while nobody asks for a fork.
  const [forking, setForking] = useState<{ before?: { turn: number; text: string } } | null>(null);
  const scroll = useRef<HTMLDivElement>(null);
  const follow = useRef(true);

  useEffect(() => { follow.current = true; setBack(null); setForking(null); }, [id]);
  useEffect(() => {
    if (follow.current && scroll.current) scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [view]);

  if (manual) {
    return (
      <div className="flex h-full items-center justify-center p-8 text-center text-sm text-gray-500">
        In the manual condition there is no agent. Choose another condition in the Menu to use one.
      </div>
    );
  }

  const goBack = (files: boolean, conversation: boolean) => {
    const to = back;
    setBack(null);
    if (!to?.turn) return;
    const turn = to.turn;
    void attempt((name) => agentChatApi.rewind(name, turn, files, conversation)).then((ok) => {
      if (ok && conversation) onDraft(to.text);
    });
  };

  const exportChat = () => {
    const url = URL.createObjectURL(new Blob([asMarkdown(items)], { type: 'text/markdown' }));
    const link = document.createElement('a');
    link.href = url;
    link.download = `chat-${id}.md`;
    link.click();
    URL.revokeObjectURL(url);
  };

  // What was not sent yet goes back to where it was typed.
  const stop = () => {
    void attempt(async (name) => {
      const { unsent } = await agentChatApi.stop(name);
      if (unsent.length > 0) onDraft([draft, ...unsent].filter(Boolean).join('\n'));
    });
  };

  const carryOut = (mode: string) => {
    void attempt((name) => agentChatApi.settings(name, { mode })).then((ok) => { if (ok) onSend(CARRY_OUT); });
  };

  // Notes can follow the end of a turn. Anything else means that the conversation went on.
  const last = items.filter((item) => item.kind !== 'notice').at(-1);
  const lastEnd = last?.kind === 'end' ? last : null;
  const runningStep = items.filter((item) => item.kind === 'tool' && !item.end).at(-1)?.seq;

  const empty = items.length === 0 && !busy;
  const composer = (
    <Composer
      chat={id}
      state={state}
      text={draft}
      onText={onDraft}
      onSend={onSend}
      onStop={stop}
      onSettings={(change) => void attempt((name) => agentChatApi.settings(name, change))}
    />
  );

  return (
    <div className="flex h-full flex-col bg-surface">
      {problem && (
        <div role="alert" className="flex items-start gap-2 mx-auto mt-1 w-[calc(100%-2rem)] max-w-3xl rounded-xl bg-error/10 px-4 py-2.5 text-sm text-error">
          <AlertTriangle size={15} className="mt-0.5 flex-shrink-0" />
          <span className="min-w-0 flex-1 whitespace-pre-wrap break-words">{problem}</span>
          <button onClick={dismissProblem} aria-label="Dismiss"><X size={13} /></button>
        </div>
      )}
      <div
        ref={scroll}
        onScroll={(e) => {
          const at = e.currentTarget;
          follow.current = at.scrollHeight - at.scrollTop - at.clientHeight < 60;
        }}
        className="flex-1 overflow-y-auto"
      >
        {empty && (
          <div className="mx-auto flex min-h-full max-w-2xl flex-col justify-center px-4 py-10">
            <h1 className="mb-7 flex items-center justify-center gap-4 font-serif text-3xl text-gray-100">
              <Nailong whole size={72} /> What shall we build?
            </h1>
            {composer}
            {start}
          </div>
        )}
        <div className={clsx('mx-auto max-w-3xl px-4 pb-6 pt-3', empty && 'hidden')}>
          {items.map((item) => (
            <Item
              key={item.seq}
              item={item}
              live={item.seq === runningStep ? view.output : ''}
              canGoBack={!busy}
              onBack={setBack}
              onFork={(before) => setForking({ before })}
              onOpenFile={onOpenFile}
              attempt={attempt}
            />
          ))}
          {view.thinking && !view.text && (
            <details className="my-2 text-sm text-gray-500">
              <summary className="cursor-pointer select-none">Thinking (shown now, not kept)</summary>
              <pre className="mt-1 max-h-48 overflow-y-auto whitespace-pre-wrap font-serif">{view.thinking}</pre>
            </details>
          )}
          {view.text && <Markdown text={view.text} />}
          {busy && (
            <p role="status" className="flex items-center gap-2 py-2 text-sm text-gray-500">
              {state?.waiting ? <CircleDot size={12} className="text-warning" /> : <Loader2 size={12} className="animate-spin" />}
              {state?.waiting ? 'Nailong waits for your answer.' : view.held || 'Working'}
            </p>
          )}
          {busy && state?.queued?.map((text, index) => (
            <p key={index} className="my-1 ml-auto w-fit max-w-[85%] truncate rounded-2xl border border-dashed border-surface-overlay px-4 py-2 text-sm text-gray-500">
              Sent when this is done: {text}
            </p>
          ))}
          {!busy && lastEnd && (
            <div className="flex flex-wrap gap-2 py-2 text-sm">
              {lastEnd.end.code === 'MAX_ITERATIONS_REACHED' && (
                <Offer onClick={() => onSend('Continue.')}>Continue</Offer>
              )}
              {state?.mode === 'plan' && lastEnd.end.status === 'completed' && (
                <>
                  <Offer onClick={() => carryOut('accept-edits')}>Carry out the plan, edit freely</Offer>
                  <Offer onClick={() => carryOut('default')}>Carry out the plan, ask before each change</Offer>
                </>
              )}
            </div>
          )}
        </div>
      </div>
      <Todos items={view.todos} />
      {!empty && (
        <div className="mx-auto w-full max-w-3xl px-4 pb-2">
          {composer}
          <div className="flex items-center gap-3 px-2 pt-2 text-xs text-gray-500">
            {!connected && <span className="flex-shrink-0 text-warning">Connecting</span>}
            {state && <span className="truncate" title={state.project}>{state.project}</span>}
            {state?.spent !== undefined && (
              <span className="flex-shrink-0" title={state.turns_without_price ? `${state.turns_without_price} turns had no price` : 'What the models cost in this chat'}>
                ${Number(state.spent).toFixed(4)}{state.budget ? ` of $${state.budget}` : ''}{state.turns_without_price ? ' +?' : ''}
              </span>
            )}
            <span className="ml-auto flex flex-shrink-0 items-center gap-3">
              {state?.can_redo && !busy && (
                <button onClick={() => void attempt(agentChatApi.redo)} className="flex items-center gap-1 hover:text-gray-100"><Redo2 size={12} /> Put files back again</button>
              )}
              {!busy && (
                <button onClick={() => setForking({})} title="Go on in a copy of this chat. This one stays as it is." className="flex items-center gap-1 hover:text-gray-100"><GitFork size={12} /> Fork</button>
              )}
              <button onClick={exportChat} className="flex items-center gap-1 hover:text-gray-100"><Download size={12} /> Export</button>
            </span>
          </div>
        </div>
      )}
      {back?.turn && id && <RewindDialog chat={id} turn={back.turn} onRewind={goBack} onClose={() => setBack(null)} />}
      {forking && <ForkDialog before={forking.before !== undefined} onFork={(ownFiles) => onFork(ownFiles, forking.before)} onClose={() => setForking(null)} />}
    </div>
  );
}

interface ItemProps {
  item: TimelineItem;
  live: string;
  canGoBack: boolean;
  onBack: (item: Extract<TimelineItem, { kind: 'user' }>) => void;
  onFork: (before: { turn: number; text: string }) => void;
  onOpenFile: (path: string) => void;
  attempt: AgentChat['attempt'];
}

function Item({ item, live, canGoBack, onBack, onFork, onOpenFile, attempt }: ItemProps) {
  switch (item.kind) {
    case 'user':
      return (
        <div className="group my-5 flex items-start justify-end gap-2">
          {item.turn && canGoBack && (
            <button onClick={() => onFork({ turn: item.turn!, text: item.text })} title="Fork from here: try another message in a copy of the chat" aria-label="Fork from before this message" className="mt-3 text-gray-500 opacity-0 transition-opacity hover:text-gray-100 focus:opacity-100 group-hover:opacity-100">
              <GitFork size={15} />
            </button>
          )}
          {item.turn && canGoBack && !item.gone && !item.copied && (
            <button onClick={() => onBack(item)} title="Go back to before this message" aria-label="Go back to before this message" className="mt-3 text-gray-500 opacity-0 transition-opacity hover:text-gray-100 focus:opacity-100 group-hover:opacity-100">
              <History size={15} />
            </button>
          )}
          <div className={clsx('max-w-[85%] rounded-2xl bg-surface-bubble px-4 py-2.5 text-base text-gray-100', item.gone && 'opacity-50')}>
            {item.how === 'steer' && <p className="text-xs text-gray-500">Said while it worked</p>}
            <p className="whitespace-pre-wrap break-words">{item.text}</p>
          </div>
        </div>
      );
    case 'text':
      return <Markdown text={item.text} />;
    case 'tool':
      return <ToolCard step={item} live={live} onOpenFile={onOpenFile} />;
    case 'ask':
      return <AskCard item={item} onAnswer={(id, choice, note) => void attempt((chat) => agentChatApi.answer(chat, id, choice, note))} />;
    case 'question':
      return <QuestionCard item={item} onReply={(id, text) => void attempt((chat) => agentChatApi.reply(chat, id, text))} />;
    case 'notice':
      return (
        <pre className={clsx('my-2 max-h-96 overflow-auto whitespace-pre-wrap font-sans text-sm', item.level === 'error' ? 'rounded-xl bg-error/10 px-4 py-2.5 text-error' : 'text-gray-500')}>
          {item.text}
        </pre>
      );
    case 'forked':
      return (
        <p className="my-4 text-center text-sm text-gray-500">
          Forked here. The first chat stays as it was.{' '}
          {!item.copy ? 'Both work on the same files.' : item.removed ? 'Its own files were removed later, and it goes on in the folder it came from.' : 'This one has its own copy of the files.'}
        </p>
      );
    case 'rewound':
      return (
        <p className="my-4 text-center text-sm text-gray-500">
          Went back. {item.conversation ? 'The conversation continues from here.' : 'The conversation stayed.'}{' '}
          {item.files === null ? 'Files stayed as they were.' : `${item.files} ${item.files === 1 ? 'file' : 'files'} put back.`}
        </p>
      );
    case 'end': {
      const { end } = item;
      const good = end.status === 'completed';
      return (
        <p className={clsx('my-2 text-xs', good ? 'text-gray-500' : 'text-warning')}>
          {good ? 'Done' : end.code === 'MAX_ITERATIONS_REACHED' ? 'Stopped at the limit of steps' : `Ended: ${end.status}`}
          {end.seconds > 0 && ` in ${end.seconds} s`}
          {end.steps ? `, ${end.steps} model ${end.steps === 1 ? 'call' : 'calls'}` : ''}
        </p>
      );
    }
  }
}

const Markdown = memo(function Markdown({ text }: { text: string }) {
  return (
    <div className="chat-text my-4 text-gray-100">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{text}</ReactMarkdown>
    </div>
  );
});

function Offer({ onClick, children }: { onClick: () => void; children: React.ReactNode }) {
  return (
    <button onClick={onClick} className="rounded-lg border border-surface-overlay bg-surface-card px-3 py-1.5 text-gray-200 hover:bg-surface-elevated">{children}</button>
  );
}

function Todos({ items }: { items: Todo[] }) {
  const [open, setOpen] = useState(true);
  const done = useMemo(() => items.filter((item) => item.status === 'completed').length, [items]);
  if (items.length === 0 || done === items.length) return null;
  return (
    <div className="mx-auto w-full max-w-3xl px-6 py-2 text-sm">
      <button onClick={() => setOpen(!open)} aria-expanded={open} className="text-gray-500 hover:text-gray-200">
        Steps of this task: {done} of {items.length} done
      </button>
      {open && (
        <ul className="mt-1 max-h-32 space-y-0.5 overflow-y-auto">
          {items.map((item, index) => (
            <li key={index} className={clsx('flex items-center gap-2', item.status === 'completed' ? 'text-gray-600 line-through' : item.status === 'in_progress' ? 'text-gray-100' : 'text-gray-400')}>
              {item.status === 'completed' ? <CheckCircle2 size={11} className="text-success" />
                : item.status === 'in_progress' ? <CircleDot size={11} className="text-accent" /> : <Circle size={11} />}
              {item.content}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
