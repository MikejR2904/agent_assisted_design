'use client';

import { useCallback, useEffect, useState } from 'react';
import { Download, RefreshCw } from 'lucide-react';
import { clsx } from 'clsx';
import { agentChatApi } from '@/lib/agentChat/api';
import { toolName } from '@/lib/agentChat/gates';
import type { Evidence, EvidenceRun } from '@/lib/agentChat/types';
import { IconButton } from '@/components/shell/Shell';
import { LogDrawer, type Logged } from './LogDrawer';
import { when, who } from './TraceParts';

const STATES: Record<Evidence['state'], [string, string]> = {
  same: ['This chat agrees with its signed record', 'Every message, step and file it shows is also what was signed when it happened.'],
  differs: ['This chat was changed after it happened', 'It shows something other than what was signed. Trust the signed record.'],
  broken: ['The signed record of this chat does not hold', 'Something in it was changed, added or taken out.'],
  missing: ['Part of the signed record is gone', 'What the chat shows there rests on the chat file alone.'],
  hidden: ['This chat leaves something out', 'The signed record has work of this chat that the chat does not show.'],
  empty: ['Nothing to check yet', 'Work of the agent in this chat is signed as it happens and shows up here.'],
};
const RUNS: Record<EvidenceRun['state'], string> = {
  same: 'Agrees',
  differs: 'Differs',
  broken: 'Does not hold',
  missing: 'No record',
  hidden: 'Not in the chat',
  open: 'No end yet',
};
const FEW = 6;
const TITLE = 70;
const LINK = 'text-gray-400 underline decoration-surface-overlay underline-offset-2 hover:text-gray-100';

interface EvidencePanelProps {
  workspace: string;
  chat: string | null;
  /** Changes when the chat went on. */
  version: string;
}

/** Whether the record of a chat is whole, who decided what, and what the check cannot see. */
export function EvidencePanel({ workspace, chat, version }: EvidencePanelProps) {
  const [held, setHeld] = useState<{ of: string; evidence: Evidence } | null>(null);
  const [problem, setProblem] = useState('');
  const [again, setAgain] = useState(0);
  const [logged, setLogged] = useState<Logged | null>(null);
  const of = `${workspace}/${chat}`;
  useEffect(() => {
    if (chat === null) return;
    let left = false;
    agentChatApi.evidence(workspace, chat)
      .then((evidence) => { if (!left) { setHeld({ of, evidence }); setProblem(''); } })
      .catch((err: Error) => { if (!left) setProblem(err.message); });
    return () => { left = true; };
  }, [workspace, chat, of, version, again]);
  const look = useCallback(() => setAgain((count) => count + 1), []);
  const evidence = held?.of === of ? held.evidence : null;

  if (!evidence || chat === null) return <p className="p-8 text-center text-sm text-gray-500">{chat === null ? 'Open a chat to check its record.' : problem || 'Checking the record'}</p>;
  const good = evidence.state === 'same' || evidence.state === 'empty';
  const [title, text] = STATES[evidence.state];
  const { logs, gone } = evidence.folder;
  const bad = logs.some((log) => log.problems.length > 0) || gone.length > 0;
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-3xl space-y-10 px-4 pb-12 pt-4 text-sm">
        <div className="flex items-start gap-3">
          <div className="flex-1">
            <h1 className={clsx('font-serif text-2xl', good ? 'text-gray-100' : 'text-error')}>{title}</h1>
            <p className="mt-1 text-gray-500">{text}</p>
            {evidence.copied > 0 && <p className="mt-1 text-gray-500">What came from the chat it was forked from is checked there.</p>}
          </div>
          {evidence.runs.length > 0 && (
            <a href={agentChatApi.logFile(workspace, chat)} download className="flex flex-shrink-0 items-center gap-2 rounded-lg border border-surface-overlay px-3 py-1.5 text-gray-200 hover:bg-surface-elevated">
              <Download size={14} /> Download the record
            </a>
          )}
          <IconButton label="Check again" onClick={look}><RefreshCw size={15} /></IconButton>
        </div>
        {problem && <p role="alert" className="rounded-xl bg-error/10 px-4 py-2.5 text-error">{problem}</p>}

        {evidence.runs.length > 0 && (
          <Section title="What the agent did">
            <Few items={evidence.runs} render={(run) => <Run key={run.run} run={run} onRead={() => setLogged({ run: run.run, title: run.asked.length > TITLE ? `${run.asked.slice(0, TITLE)}…` : run.asked || 'Without a message' })} />} />
          </Section>
        )}

        <Section title="Who decided">
          {evidence.decisions.length === 0 && <p className="text-gray-500">Nothing had to be allowed or decided so far.</p>}
          <Few items={evidence.decisions} render={(item, index) => (
            <div key={index} className="flex gap-3 border-b border-surface-overlay py-2 last:border-0">
              <time className="w-40 flex-shrink-0 text-gray-500">{when(item.at)}</time>
              <p className="min-w-0 flex-1 break-words text-gray-300">
                {who(item.by)} <span className={item.yes ? 'text-success' : 'text-warning'}>{item.yes ? 'allowed' : 'declined'}</span> {toolName(item.what)}
                {item.about && <span className="text-gray-500">: {item.about}</span>}
                {!item.person && item.by !== 'session' && <span className="text-gray-500"> (a rule, not a person)</span>}
                {!item.signed && <span className="text-error"> The signature does not hold.</span>}
              </p>
            </div>
          )} />
        </Section>

        <Section title="The records of this folder">
          {!bad && <p className="text-gray-300">Nothing is missing, and no line was changed.</p>}
          {logs.map((log) => (
            <div key={log.name}>
              <p className="text-gray-400">{log.name.replace(/^./, (letter) => letter.toUpperCase())}: {log.records} {log.records === 1 ? 'line' : 'lines'}{log.older > 0 && `, ${log.older} of them from before lines were signed`}. <button onClick={() => setLogged({ log: log.id, title: log.name.replace(/^./, (letter) => letter.toUpperCase()) })} className={LINK}>Read</button></p>
              {log.problems.map((item) => <p key={item} className="mt-1 text-error">{item}.</p>)}
            </div>
          ))}
          {gone.length > 0 && <p className="text-error">{gone.length} {gone.length === 1 ? 'run was' : 'runs were'} signed and {gone.length === 1 ? 'is' : 'are'} gone: {gone.slice(0, 5).join(', ')}</p>}
        </Section>

        <Section title="What this check cannot catch">
          <ul className="list-disc space-y-1.5 pl-5 text-gray-400">
            {evidence.assurance.cannot_catch.map((item) => <li key={item}>{item.replace(/^./, (letter) => letter.toUpperCase())}</li>)}
          </ul>
          {evidence.assurance.store && <p className="text-gray-500">The key that signs, and the copies that are compared, are {evidence.assurance.level === 'local' ? 'on this computer, outside the project' : 'outside this computer'}.</p>}
        </Section>
      </div>
      {logged && <LogDrawer workspace={workspace} chat={chat} logged={logged} onClose={() => setLogged(null)} />}
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="text-base font-semibold text-gray-100">{title}</h2>
      <div className="mt-2 space-y-2">{children}</div>
    </section>
  );
}

function Few<T>({ items, render }: { items: T[]; render: (item: T, index: number) => React.ReactNode }) {
  const [all, setAll] = useState(false);
  return (
    <>
      <div>{items.slice(0, all ? undefined : FEW).map(render)}</div>
      {!all && items.length > FEW && <button onClick={() => setAll(true)} className="text-gray-500 hover:text-gray-100">Show {items.length - FEW} more</button>}
    </>
  );
}

function Run({ run, onRead }: { run: EvidenceRun; onRead: () => void }) {
  const bad = run.state !== 'same' && run.state !== 'open';
  return (
    <div className="border-b border-surface-overlay py-2 last:border-0">
      <div className="flex gap-3">
        <time className="w-40 flex-shrink-0 text-gray-500">{run.at ? when(run.at) : 'unknown'}</time>
        <p className="min-w-0 flex-1 truncate text-gray-300" title={run.asked}>{run.asked || 'Without a message'}</p>
        {run.state !== 'missing' && <button onClick={onRead} className={clsx('flex-shrink-0', LINK)}>Read the log</button>}
        <span className="flex-shrink-0 text-gray-500">{run.steps} {run.steps === 1 ? 'step' : 'steps'}</span>
        <span className={clsx('w-28 flex-shrink-0 text-right', bad ? 'text-error' : run.state === 'same' ? 'text-success' : 'text-gray-500')}>{RUNS[run.state]}</span>
      </div>
      {[...run.apart, ...run.problems].map((item) => <p key={item} className="ml-[10.75rem] mt-1 break-words text-error">{item}</p>)}
    </div>
  );
}
