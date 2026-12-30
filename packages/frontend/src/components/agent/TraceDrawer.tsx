'use client';

import { useEffect, useState } from 'react';
import { clsx } from 'clsx';
import { agentChatApi } from '@/lib/agentChat/api';
import { limitOf, toolName, valueOf } from '@/lib/agentChat/gates';
import type { GateNumber, Origin, Trace, TraceStep } from '@/lib/agentChat/types';
import { Drawer } from '@/components/shell/Shell';

export interface Asked {
  workspace: string;
  report: string;
  number: string;
}

interface TraceDrawerProps {
  asked: Asked;
  onClose: () => void;
  onOpenChat: (id: string, title: string) => void;
  onOpenFile: (path: string) => void;
}

const when = (at: string) => new Date(at).toLocaleString();
const ANSWERS: Record<string, string> = { once: 'You allowed it once', session: 'You allowed it for this chat', always: 'You allowed it always', no: 'You declined it' };

/** Where one number comes from: report, step, message, files, and what its limit rests on. */
export function TraceDrawer({ asked, onClose, onOpenChat, onOpenFile }: TraceDrawerProps) {
  const [trace, setTrace] = useState<Trace | null>(null);
  const [problem, setProblem] = useState('');
  const { workspace, report, number } = asked;
  useEffect(() => {
    let left = false;
    setTrace(null);
    setProblem('');
    agentChatApi.trace(workspace, report, number)
      .then((found) => { if (!left) setTrace(found); })
      .catch((err: Error) => { if (!left) setProblem(err.message); });
    return () => { left = true; };
  }, [workspace, report, number]);

  return (
    <Drawer title={number.replace(/^./, (letter) => letter.toUpperCase())} width={620} onClose={onClose}>
      <div className="h-full space-y-7 overflow-y-auto px-5 pb-10 pt-2 text-sm">
        {problem && <p role="alert" className="rounded-xl bg-error/10 px-4 py-2.5 text-error">{problem}</p>}
        {!trace && !problem && <p className="text-gray-500">Following it back</p>}
        {trace && <Shown trace={trace} onOpenChat={onOpenChat} onOpenFile={onOpenFile} />}
      </div>
    </Drawer>
  );
}

function Shown({ trace, onOpenChat, onOpenFile }: { trace: Trace } & Pick<TraceDrawerProps, 'onOpenChat' | 'onOpenFile'>) {
  const number = { ...trace, name: trace.number, limit: trace.limit ?? 'a value', good: null, waived: false } as GateNumber;
  const { made } = trace;
  const unknown = trace.files.filter((file) => file.by === null);
  return (
    <>
      <section>
        <p className="font-serif text-3xl text-gray-100">{valueOf(number)}</p>
        <p className="mt-1 text-gray-500">{limitOf(number)}</p>
        {trace.problem && <p className="mt-2 text-warning">{trace.problem}</p>}
      </section>

      <Part title="The report that gives it">
        {!made ? (
          <p className="text-gray-500">No report was made yet. {toolName(trace.tool)} writes it into {trace.file}.</p>
        ) : (
          <>
            <p className="text-gray-300">
              {toolName(trace.tool)} wrote <FileLink path={trace.file} onOpenFile={onOpenFile} />{made.where ? ` on ${made.where}` : ''}, {when(made.at)}.
            </p>
            {made.tools && <p className="text-gray-500">{Object.values(made.tools).join(', ')}. The person who brought the result answers for it.</p>}
            {made.from_fork && <p className="text-gray-500">It was made in fork {made.from_fork}, which was kept.</p>}
            {made.step ? <Step step={made.step} onOpenChat={onOpenChat} /> : <p className="text-gray-500">Which step of a chat ran the tool is not on record.</p>}
          </>
        )}
      </Part>

      {made && (
        <Part title="The files it was made from" about="A step is named when it left exactly the content that the tool read.">
          <ul className="space-y-3">
            {trace.files.filter((file) => file.by !== null).map((file) => (
              <li key={file.path}>
                <FileLink path={file.path} onOpenFile={onOpenFile} />
                {!file.same && <span className="text-warning"> changed since</span>}
                <Who by={file.by} onOpenChat={onOpenChat} />
              </li>
            ))}
          </ul>
          {unknown.length > 0 && (
            <details className="text-gray-500" open={unknown.length < 4}>
              <summary className="cursor-pointer">{unknown.length} {unknown.length === 1 ? 'file' : 'files'} no recorded step wrote</summary>
              <p className="mt-1">They were there before, or came from another program. Git may know more.</p>
              <ul className="mt-2 space-y-1">
                {unknown.map((file) => (
                  <li key={file.path}><FileLink path={file.path} onOpenFile={onOpenFile} />{!file.same && <span className="text-warning"> changed since</span>}</li>
                ))}
              </ul>
            </details>
          )}
        </Part>
      )}

      {trace.turned && (
        <Part title="When it went wrong" about="These files changed between the last good run and the first bad one. That is where to look first, and no proof of the cause.">
          <p className="text-gray-300">From {trace.turned.from} to {trace.turned.to}, {when(trace.turned.at)}</p>
          <ul className="space-y-3">
            {trace.turned.files.map((file) => (
              <li key={file.path}><FileLink path={file.path} onOpenFile={onOpenFile} /><Who by={file.by} onOpenChat={onOpenChat} /></li>
            ))}
          </ul>
        </Part>
      )}

      <Part title="Where the limit comes from">
        <p className="text-gray-300">{trace.source.replace(/^./, (letter) => letter.toUpperCase())}</p>
        {trace.note && <p className="text-gray-500">{trace.note}</p>}
        {trace.behind.map((item) => (
          <p key={item.id} className="text-gray-400"><span className="text-gray-200">{item.id}</span> {item.text}</p>
        ))}
      </Part>

      <Part title="Who decided">
        {trace.decision ? (
          <p className="text-gray-300">
            {trace.decision.approved ? 'Approved' : 'Sent back'} by {trace.decision.by}, {when(trace.decision.at)}{trace.decision.reason && `: ${trace.decision.reason}`}
            {trace.decision.waived[trace.number] && <span className="block text-warning">With an exception for this number: {trace.decision.waived[trace.number]}</span>}
            {!trace.decision.about_this && <span className="block text-warning">Something changed after that, so it no longer counts.</span>}
          </p>
        ) : <p className="text-gray-500">Nobody has decided on this gate.</p>}
      </Part>

      {trace.history.length > 1 && (
        <Part title="Every run">
          <ul className="space-y-1.5">
            {trace.history.map((run, index) => (
              <li key={index} className="flex gap-3">
                <time className="w-40 flex-shrink-0 text-gray-500">{when(run.at)}</time>
                <span className={clsx('w-20 flex-shrink-0', run.good === false ? 'text-error' : run.good ? 'text-success' : 'text-gray-500')}>{run.value ?? 'no number'}</span>
                <span className="min-w-0 truncate text-gray-500" title={run.changed.join('\n')}>
                  {run.changed.length === 0 ? (index === trace.history.length - 1 ? 'first run' : 'the same files') : `${run.changed[0]}${run.changed.length > 1 ? ` and ${run.changed.length - 1} more` : ''}`}
                </span>
              </li>
            ))}
          </ul>
        </Part>
      )}
    </>
  );
}

function Part({ title, about, children }: { title: string; about?: string; children: React.ReactNode }) {
  return (
    <section>
      <h3 className="text-base text-gray-100">{title}</h3>
      {about && <p className="mt-0.5 text-gray-500">{about}</p>}
      <div className="mt-2 space-y-2">{children}</div>
    </section>
  );
}

function FileLink({ path, onOpenFile }: { path: string; onOpenFile: (path: string) => void }) {
  return <button onClick={() => onOpenFile(path)} className="break-all text-left font-mono text-xs text-gray-200 hover:underline">{path}</button>;
}

function Who({ by, onOpenChat }: { by: Origin; onOpenChat: TraceDrawerProps['onOpenChat'] }) {
  if (by === null) return <p className="text-gray-500">No recorded step wrote this.</p>;
  if ('editor' in by) return <p className="text-gray-500">Saved in the editor, {when(by.at)}</p>;
  return <Step step={by} onOpenChat={onOpenChat} />;
}

function Step({ step, onOpenChat }: { step: TraceStep; onOpenChat: TraceDrawerProps['onOpenChat'] }) {
  return (
    <div className="mt-1.5 rounded-xl border border-surface-overlay bg-surface-card px-4 py-2.5">
      <p className="text-gray-300">
        {toolName(step.tool)} in <button onClick={() => onOpenChat(step.chat, step.title)} className="text-gray-100 underline decoration-surface-overlay underline-offset-2 hover:decoration-current">{step.title || 'a chat'}</button>
        <span className="text-gray-500">, {when(step.at)}</span>
      </p>
      {step.asked && <p className="mt-1 line-clamp-3 text-gray-500">You asked: {step.asked}</p>}
      {step.said && <p className="mt-1 line-clamp-4 text-gray-500">It said before: {step.said}</p>}
      {step.allowed && <p className="mt-1 text-gray-500">{ANSWERS[step.allowed] ?? step.allowed}</p>}
    </div>
  );
}
