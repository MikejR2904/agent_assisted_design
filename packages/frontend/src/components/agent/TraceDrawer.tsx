'use client';

import { useEffect, useState } from 'react';
import { clsx } from 'clsx';
import { agentChatApi } from '@/lib/agentChat/api';
import { limitOf, toolName, valueOf } from '@/lib/agentChat/gates';
import type { GateNumber, Trace } from '@/lib/agentChat/types';
import { Drawer } from '@/components/shell/Shell';
import { FileLink, Part, Step, when, Who } from './TraceParts';
import { WhyItFailed } from './WhyItFailed';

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
  /** The cause of a failure was found, or a lesson was kept from it. */
  onLearned: () => void;
}

/** Where one number comes from: report, step, message, files, and what its limit rests on. */
export function TraceDrawer({ asked, onClose, onOpenChat, onOpenFile, onLearned }: TraceDrawerProps) {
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
        {trace && (
          <Shown trace={trace} onOpenChat={onOpenChat} onOpenFile={onOpenFile}>
            {trace.history[0]?.good === false && <WhyItFailed asked={asked} onOpenChat={onOpenChat} onOpenFile={onOpenFile} onLearned={onLearned} />}
          </Shown>
        )}
      </div>
    </Drawer>
  );
}

function Shown({ trace, onOpenChat, onOpenFile, children }: { trace: Trace; children: React.ReactNode } & Pick<TraceDrawerProps, 'onOpenChat' | 'onOpenFile'>) {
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

      {children}

      <Part title="The report that gives it">
        {!made ? (
          <p className="text-gray-500">No report was made yet. {toolName(trace.tool)} writes it into {trace.file}.</p>
        ) : (
          <>
            <p className="text-gray-300">
              {toolName(trace.tool)} wrote <FileLink path={trace.file} onOpenFile={onOpenFile} />{made.where ? ` on ${made.where}` : ''}, {when(made.at)}.
            </p>
            {made.tools && <p className="text-gray-500">{Object.values(made.tools).join(', ')}{made.where && '. The person who brought the result answers for it'}.</p>}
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

      {trace.turned && trace.history[0]?.good !== false && (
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
