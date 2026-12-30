'use client';

import { useState } from 'react';
import {
  Check, ChevronRight, CircleHelp, FileEdit, FileText, Globe, ListTodo, Loader2, Search, Terminal, Users, Wrench, X,
} from 'lucide-react';
import { clsx } from 'clsx';
import type { Choice, TimelineItem, ToolStep } from '@/lib/agentChat/types';
import { stepSubject } from '@/lib/agentChat/view';
import { DiffView } from './DiffView';

const ICONS: Array<[RegExp, typeof Wrench]> = [
  [/command|shell|terminal|run_/, Terminal],
  [/write|edit|patch|change/, FileEdit],
  [/web|fetch|http/, Globe],
  [/todo/, ListTodo],
  [/agent|task|team|delegate/, Users],
  [/search|grep|glob|find|list/, Search],
  [/read|view|open/, FileText],
];

const iconOf = (tool: string) => ICONS.find(([names]) => names.test(tool))?.[1] ?? Wrench;
const named = (tool: string) => tool.replace(/_/g, ' ');
const titled = (tool: string) => named(tool).replace(/^./, (letter) => letter.toUpperCase());

/** What was given to a tool, without what the title or the diff says already. */
function given(step: ToolStep): string {
  const shown = Object.entries(step.arguments).filter(([, value]) => value !== null && value !== '');
  return shown
    .map(([name, value]) => `${name}: ${typeof value === 'string' ? value : JSON.stringify(value, null, 2)}`)
    .join('\n');
}

export function ToolCard({ step, live, onOpenFile }: {
  step: ToolStep;
  /** The output so far of a command that still runs. */
  live: string;
  onOpenFile: (path: string) => void;
}) {
  const end = step.end;
  const failed = end !== undefined && end.status !== 'succeeded' && end.status !== 'success';
  const [chosen, setChosen] = useState<boolean | null>(null);
  const open = chosen ?? (failed || Boolean(end?.files.length) || (!end && Boolean(live)));
  const Icon = iconOf(step.tool);
  const added = end?.files.reduce((sum, file) => sum + file.added, 0) ?? 0;
  const removed = end?.files.reduce((sum, file) => sum + file.removed, 0) ?? 0;

  return (
    <div className={clsx('my-1 overflow-hidden rounded-xl border text-sm', open ? 'my-2.5 border-surface-overlay bg-surface-card' : 'border-transparent')}>
      <button
        onClick={() => setChosen(!open)}
        aria-expanded={open}
        className="flex w-full items-center gap-2 rounded-xl px-2 py-1.5 text-left hover:bg-surface-elevated"
      >
        <ChevronRight size={14} className={clsx('flex-shrink-0 text-gray-700 transition-transform', open && 'rotate-90')} />
        <Icon size={14} className="flex-shrink-0 text-gray-500" />
        <span className="flex-shrink-0 text-gray-300">{titled(step.tool)}</span>
        <span className="truncate font-mono text-xs text-gray-500">{stepSubject(step.tool, step.arguments)}</span>
        <span className="ml-auto flex flex-shrink-0 items-center gap-2 text-xs">
          {added > 0 && <span className="text-success">+{added}</span>}
          {removed > 0 && <span className="text-error">-{removed}</span>}
          {end?.seconds !== undefined && end.seconds >= 1 && <span className="text-gray-600">{end.seconds} s</span>}
          {!end ? <Loader2 size={13} className="animate-spin text-gray-500" />
            : failed ? <span className="flex items-center gap-1 text-error"><X size={11} /> {end.status}</span>
            : <Check size={14} className="text-gray-600" aria-label="done" />}
        </span>
      </button>
      {open && (
        <div className="border-t border-surface-overlay">
          {end?.files.map((file) => (
            <div key={file.path} className="border-b border-surface-overlay last:border-0">
              <button onClick={() => onOpenFile(file.path)} className="px-3 py-1.5 font-mono text-xs text-gray-300 hover:underline">
                {file.path} <span className="text-gray-600">{file.how}</span>
              </button>
              <div className="max-h-80 overflow-y-auto"><DiffView diff={file.diff} leftOut={file.left_out} /></div>
            </div>
          ))}
          {!end?.files.length && <Block text={given(step)} label="Given" />}
          {(end?.output || live) && (!end?.files.length || failed) && (
            <Block text={end?.output || live} label={end ? 'Result' : 'So far'} more={end?.left_out} />
          )}
        </div>
      )}
    </div>
  );
}

function Block({ text, label, more = 0 }: { text: string; label: string; more?: number }) {
  if (!text.trim()) return null;
  return (
    <div className="px-3 py-1.5">
      <p className="text-xs text-gray-500">{label}</p>
      <pre className="max-h-72 overflow-auto whitespace-pre-wrap break-words font-mono text-xs text-gray-300">{text}</pre>
      {more > 0 && <p className="text-xs text-gray-500">{more} more characters are in the records of the run.</p>}
    </div>
  );
}

/** What is asked for. When it holds a diff, that part is drawn as one. */
function Description({ text }: { text: string }) {
  const at = text.search(/^--- .*\n\+\+\+ .*\n@@ /m);
  const words = at < 0 ? text : text.slice(0, at);
  const diff = at < 0 ? '' : text.slice(at).split('\n').slice(2).join('\n').trimEnd();
  return (
    <div className="my-3 max-h-80 overflow-auto rounded-lg border border-surface-overlay bg-surface">
      <pre className="whitespace-pre-wrap break-words p-2.5 font-mono text-xs text-gray-200">{words.trim()}</pre>
      {diff && <DiffView diff={diff} />}
    </div>
  );
}

const ASKED: Record<string, string> = {
  write_file: 'write this file',
  edit_file: 'change this file',
  run_command: 'run this command',
};
const CHOICES: Record<Choice, string> = {
  once: 'Allow once',
  session: 'Allow in this chat',
  always: 'Always allow here',
  no: 'Decline',
};
const ANSWERED: Record<string, string> = {
  once: 'allowed once', session: 'allowed in this chat', always: 'always allowed here', no: 'declined', stopped: 'stopped',
};

export function AskCard({ item, onAnswer }: {
  item: Extract<TimelineItem, { kind: 'ask' }>;
  onAnswer: (id: string, choice: Choice, note: string) => void;
}) {
  const { ask, answer } = item;
  const [note, setNote] = useState('');
  if (answer) {
    return (
      <p className="my-1 flex items-center gap-2 pl-8 pr-2 text-xs text-gray-500">
        <span className={clsx('flex-shrink-0', answer.choice === 'no' || answer.choice === 'stopped' ? 'text-error' : '')}>
          You: {ANSWERED[answer.choice] ?? answer.choice}
        </span>
        {answer.text && <span className="truncate">“{answer.text}”</span>}
      </p>
    );
  }
  return (
    <div className="my-4 rounded-2xl border border-surface-overlay bg-surface-card p-4 shadow-card" role="group" aria-label="Permission">
      <p className="flex items-center gap-2 text-base text-gray-100">
        <span className="h-2 w-2 flex-shrink-0 rounded-full bg-accent" /> May Nailong {ASKED[ask.tool] ?? `use ${named(ask.tool)}`}?
      </p>
      <Description text={ask.description || ask.subject} />
      <input
        value={note}
        onChange={(e) => setNote(e.target.value)}
        aria-label="What to do instead"
        placeholder="If you decline: say what to do instead (optional)"
        className="mb-3 w-full rounded-lg border border-surface-overlay bg-transparent px-3 py-2 text-sm text-gray-200 placeholder:text-gray-600 focus:border-accent/50 focus:outline-none"
      />
      <div className="flex flex-wrap gap-2">
        {ask.choices.map((choice) => (
          <button
            key={choice}
            onClick={() => onAnswer(ask.id, choice, note)}
            title={choice === 'always' ? `Do not ask again in this project for: ${ask.subject}` : undefined}
            className={clsx(
              'rounded-lg border px-3.5 py-1.5 text-sm transition-colors',
              choice === 'once' && 'border-transparent bg-accent text-on-accent hover:bg-accent-hover',
              choice === 'no' && 'border-surface-overlay text-error hover:bg-error/10',
              (choice === 'session' || choice === 'always') && 'border-surface-overlay text-gray-200 hover:bg-surface-elevated',
            )}
          >
            {CHOICES[choice]}
          </button>
        ))}
      </div>
    </div>
  );
}

export function QuestionCard({ item, onReply }: {
  item: Extract<TimelineItem, { kind: 'question' }>;
  onReply: (id: string, text: string) => void;
}) {
  const [text, setText] = useState('');
  const { question, answer } = item;
  return (
    <div className="my-4 rounded-2xl border border-surface-overlay bg-surface-card p-4 shadow-card" role="group" aria-label="Question">
      <p className="flex items-start gap-2 text-base text-gray-100">
        <CircleHelp size={16} className="mt-1 flex-shrink-0 text-accent" />
        <span className="whitespace-pre-wrap">{question.text}</span>
      </p>
      {answer ? (
        <p className="mt-1.5 pl-6 text-sm text-gray-500">{answer.text || 'No answer.'}</p>
      ) : (
        <form
          className="mt-2 flex gap-2"
          onSubmit={(e) => { e.preventDefault(); if (text.trim()) onReply(question.id, text); }}
        >
          <input
            autoFocus
            value={text}
            onChange={(e) => setText(e.target.value)}
            aria-label="Your answer"
            className="min-w-0 flex-1 rounded-lg border border-surface-overlay bg-transparent px-3 py-2 text-sm text-gray-200 focus:border-accent/50 focus:outline-none"
          />
          <button className="rounded-lg bg-accent px-4 text-sm text-on-accent hover:bg-accent-hover">Answer</button>
        </form>
      )}
    </div>
  );
}
