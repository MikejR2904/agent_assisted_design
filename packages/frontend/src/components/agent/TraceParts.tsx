'use client';

import { toolName } from '@/lib/agentChat/gates';
import type { Origin, StepRecord, TraceStep } from '@/lib/agentChat/types';

export type OpenChat = (id: string, title: string) => void;

export const when = (at: string): string => new Date(at).toLocaleString();
const NAMES: Record<string, string> = { 'the person at the page': 'You', session: 'Your answer for the whole chat' };
/** Who decided, as the start of a sentence. */
export const who = (by: string): string => NAMES[by] ?? by.replace(/^./, (letter) => letter.toUpperCase());
const ANSWERS: Record<string, string> = { once: 'You allowed it once', session: 'You allowed it for this chat', always: 'You allowed it always', no: 'You declined it' };

export function Part({ title, about, children }: { title: string; about?: string; children: React.ReactNode }) {
  return (
    <section>
      <h3 className="text-base text-gray-100">{title}</h3>
      {about && <p className="mt-0.5 text-gray-500">{about}</p>}
      <div className="mt-2 space-y-2">{children}</div>
    </section>
  );
}

export function FileLink({ path, onOpenFile }: { path: string; onOpenFile: (path: string) => void }) {
  return <button onClick={() => onOpenFile(path)} className="break-all text-left font-mono text-xs text-gray-200 hover:underline">{path}</button>;
}

export function Who({ by, onOpenChat }: { by: Origin; onOpenChat: OpenChat }) {
  if (by === null) return <p className="text-gray-500">No recorded step wrote this.</p>;
  if ('editor' in by) return <p className="text-gray-500">Saved in the editor, {when(by.at)}</p>;
  return <Step step={by} onOpenChat={onOpenChat} />;
}

export function Step({ step, onOpenChat }: { step: TraceStep; onOpenChat: OpenChat }) {
  return (
    <div className="mt-1.5 rounded-xl border border-surface-overlay bg-surface-card px-4 py-2.5">
      <p className="text-gray-300">
        {toolName(step.tool)} in <button onClick={() => onOpenChat(step.chat, step.title)} className="text-gray-100 underline decoration-surface-overlay underline-offset-2 hover:decoration-current">{step.title || 'a chat'}</button>
        <span className="text-gray-500">, {when(step.at)}</span>
      </p>
      {step.asked && <p className="mt-1 line-clamp-3 text-gray-500">You asked: {step.asked}</p>}
      {step.said && <p className="mt-1 line-clamp-4 text-gray-500">It said before: {step.said}</p>}
      {step.allowed && <p className="mt-1 text-gray-500">{ANSWERS[step.allowed] ?? step.allowed}</p>}
      <Signed record={step.record} />
    </div>
  );
}

/** Whether what is shown above is also what was signed. */
function Signed({ record }: { record: StepRecord }) {
  if (record.state === 'same') return <p className="mt-1 text-gray-500">The signed record says the same.</p>;
  if (record.state === 'unlinked') return <p className="mt-1 text-gray-500">From before chats were linked to the signed record, so this is not checked.</p>;
  const text = {
    differs: 'The chat file does not agree with the signed record. Trust the record:',
    broken: 'The signed record of this step does not hold:',
    missing: 'The signed record of this step is gone, so this rests on the chat file alone.',
  }[record.state];
  return (
    <div role="alert" className="mt-2 rounded-lg bg-error/10 px-3 py-2 text-error">
      <p>{text}</p>
      {record.apart.map((item) => <p key={item} className="mt-1 break-words">{item.replace(/^./, (letter) => letter.toUpperCase())}</p>)}
    </div>
  );
}
