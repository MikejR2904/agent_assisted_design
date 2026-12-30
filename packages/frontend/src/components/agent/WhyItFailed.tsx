'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { agentChatApi } from '@/lib/agentChat/api';
import type { LessonText, Why } from '@/lib/agentChat/types';
import { DiffView } from './DiffView';
import type { Asked } from './TraceDrawer';
import { FileLink, Part, when, Who, type OpenChat } from './TraceParts';

const EVERY_MS = 1000;
const BUTTON = 'rounded-lg border border-surface-overlay px-3 py-1.5 text-gray-200 hover:bg-surface-elevated disabled:opacity-50';
const FIELDS: Array<[keyof LessonText, string]> = [['cause', 'Cause'], ['signs', 'Signs'], ['do', 'What to do'], ['limits', 'Limits']];
const UNPROVEN: Record<string, string> = {
  'not repeated': 'Not proven. The same files gave another result this time, so the number changes from run to run.',
  'not in these files': 'Not proven. It still fails with every change put back, so the cause is outside these files: the tool, its version or this computer.',
  stopped: 'Not proven. It needed more runs than one search may make.',
};

type Found = NonNullable<Why['found']>;

interface WhyItFailedProps {
  asked: Asked;
  onOpenChat: OpenChat;
  onOpenFile: (path: string) => void;
  onLearned: () => void;
}

/** Guesses first, then an experiment that puts changes back in a copy and runs the tool again. */
export function WhyItFailed({ asked, onOpenChat, onOpenFile, onLearned }: WhyItFailedProps) {
  const { workspace, report, number } = asked;
  const [why, setWhy] = useState<Why | null>(null);
  const [problem, setProblem] = useState('');
  const file = useRef<HTMLInputElement>(null);
  const here = useRef(true);
  useEffect(() => { here.current = true; return () => { here.current = false; }; }, []);

  const run = useCallback(async (work: () => Promise<Why>) => {
    try {
      const found = await work();
      if (here.current) { setWhy(found); setProblem(''); }
      return true;
    } catch (err) {
      if (here.current) setProblem((err as Error).message);
      return false;
    }
  }, []);
  const look = useCallback(() => agentChatApi.why(workspace, report, number), [workspace, report, number]);
  useEffect(() => { void run(look); }, [run, look]);

  const running = why?.running ?? false;
  const proven = why?.found?.id;
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => void run(look), EVERY_MS);
    return () => clearInterval(timer);
  }, [running, run, look]);
  const known = useRef<string | undefined>();
  useEffect(() => {
    if (proven && known.current !== undefined && known.current !== proven) onLearned();
    if (why) known.current = proven ?? '';
  }, [why, proven, onLearned]);

  if (!why) return problem ? <p role="alert" className="text-error">{problem}</p> : null;
  const { found } = why;
  const away = (why.not_here?.length ?? 0) > 0;
  const bringBack = async (result: File) => {
    await run(async () => { await agentChatApi.jobBack(workspace, result); return look(); });
  };
  return (
    <Part title="Why did this fail?">
      {problem && <p role="alert" className="rounded-xl bg-error/10 px-4 py-2.5 text-error">{problem}</p>}
      {why.failed && !running && <p role="alert" className="rounded-xl bg-error/10 px-4 py-2.5 text-error">The test stopped: {why.failed}</p>}
      {found ? (
        <Shown found={found} why={why} onOpenChat={onOpenChat} onOpenFile={onOpenFile} onLearn={(by, text) => run(() => agentChatApi.learnWhy(workspace, report, number, found.id, by, text)).then((kept) => { if (kept) onLearned(); })} />
      ) : why.guesses.length > 0 && (
        <>
          <p className="text-gray-500">It was good on {when(why.good_at ?? '')} and failed on {when(why.bad_at ?? '')}. These files changed in between, the likeliest first. The order is a guess.</p>
          <ol className="space-y-3">
            {why.guesses.map((guess) => (
              <li key={guess.path}>
                <FileLink path={guess.path} onOpenFile={onOpenFile} />
                <span className="text-gray-500"> <Lines change={guess} />{guess.why && `. Look here because ${guess.why}.`}</span>
                <Who by={guess.by} onOpenChat={onOpenChat} />
              </li>
            ))}
          </ol>
        </>
      )}
      {!why.can && why.text && <p className="text-gray-500">{why.text}</p>}
      {why.can && !found && !running && (
        away ? (
          <div className="space-y-2">
            <p className="text-gray-400">
              {why.not_here?.join(' and ')} is not installed on this computer.{' '}
              {why.job ? <>Unpack job {why.job} on one that has it, run <code className="text-gray-200">python3 run.py</code> there, and bring result-{why.job}.zip back.</>
                : 'The test can go to one that has it.'}
            </p>
            {!why.job ? <button className={BUTTON} onClick={() => void run(() => agentChatApi.tryWhy('job', workspace, report, number))}>Pack the test as a job</button> : (
              <div className="flex gap-2">
                <a className={BUTTON} href={agentChatApi.jobFile(workspace, why.job)} download>Download the job</a>
                <button className={BUTTON} onClick={() => file.current?.click()}>Bring the result back</button>
                <input ref={file} type="file" accept=".zip" aria-label={`Result of job ${why.job}`} className="hidden" onChange={(e) => { const chosen = e.target.files?.[0]; e.target.value = ''; if (chosen) void bringBack(chosen); }} />
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-2">
            <button className={BUTTON} onClick={() => void run(() => agentChatApi.tryWhy('try', workspace, report, number))}>Find the change that did it</button>
            <p className="text-gray-500">
              This puts the changes back in a copy, one after another, and runs the tool again each time. Your files stay as they are and no model is asked.
              {why.asks && <span className="text-gray-300"> It runs {why.asks} on this computer.</span>}
            </p>
          </div>
        )
      )}
      {running && <p role="status" className="text-gray-300">Putting changes back and running it again. {why.runs} {why.runs === 1 ? 'run' : 'runs'} so far.</p>}
    </Part>
  );
}

function Lines({ change }: { change: { how: string; added: number; removed: number; held: boolean } }) {
  if (!change.held) return <>{change.how}</>;
  return <>{change.how}, +{change.added} -{change.removed}</>;
}

function verdict({ sets, enough }: Found): string {
  if (sets.length > 1) return `Proven. ${sets.length} changes fail only together: putting any one of them back makes the number good.`;
  const several = sets[0].length > 1;
  const text = several ? `Proven. These ${sets[0].length} changes have to be put back together to make the number good.` : 'Proven. Putting this one change back makes the number good, both times it was tried.';
  return enough ? `${text} ${several ? 'They fail' : 'It fails'} also without the other changes.` : text;
}

function Shown({ found, why, onOpenChat, onOpenFile, onLearn }: {
  found: Found;
  why: Why;
  onOpenChat: OpenChat;
  onOpenFile: (path: string) => void;
  onLearn: (by: string, text: LessonText) => Promise<void>;
}) {
  const proven = found.verdict === 'proven';
  return (
    <>
      <p className={proven ? 'text-gray-100' : 'text-warning'}>{proven ? verdict(found) : UNPROVEN[found.verdict]}</p>
      {found.where && <p className="text-gray-500">It was tried on {found.where}. The person who brought the result answers for it.</p>}
      {found.files.map((file) => (
        <div key={file.path} className="space-y-2">
          <FileLink path={file.path} onOpenFile={onOpenFile} />
          {file.checks && <p className="text-warning">This file is part of what checks the design. A stricter check may have shown a fault that was there before.</p>}
          {file.diff && <div className="max-h-72 overflow-auto rounded-xl border border-surface-overlay"><DiffView diff={file.diff} /></div>}
          <Who by={file.by} onOpenChat={onOpenChat} />
        </div>
      ))}
      <details className="text-gray-500">
        <summary className="cursor-pointer">{found.runs.length} runs, {when(found.at)}</summary>
        <ol className="mt-2 space-y-1">
          {found.runs.map((run, index) => (
            <li key={index} className="flex gap-3">
              <span className={run.good ? 'w-20 flex-shrink-0 text-success' : 'w-20 flex-shrink-0 text-error'}>{run.value ?? 'no number'}</span>
              <span className="min-w-0 break-words">
                {run.version ? 'with an earlier version of the file' : run.back.length === 0 ? 'as it failed' : run.back.length === why.guesses.length ? 'with every change put back' : `with ${run.back.join(', ')} put back`}
                {run.text && `: ${run.text}`}
              </span>
            </li>
          ))}
        </ol>
      </details>
      {found.reached && <Reached reached={found.reached} onOpenChat={onOpenChat} />}
      {found.lesson ? <p className="text-gray-400">Lesson {found.lesson.id} was kept from this. It is {found.lesson.status} and listed in the settings under Learning.</p>
        : found.draft && <Draft key={found.id} draft={found.draft} onLearn={onLearn} />}
    </>
  );
}

function Reached({ reached, onOpenChat }: { reached: NonNullable<Found['reached']>; onOpenChat: OpenChat }) {
  const others = reached.reports.filter((report) => report.now || !report.passed);
  const nothing = !others.length && !reached.decisions.length && !reached.forks.length && !reached.lessons.length && !reached.chats.length;
  return (
    <div className="space-y-1 rounded-xl border border-surface-overlay bg-surface-card px-4 py-3 text-gray-400">
      <p className="text-gray-200">What was built on it</p>
      <p>{reached.repaired ? `The number was good again on ${when(reached.repaired)}.` : reached.still ? 'The change is still in the files.' : 'The change is not in the files any more. Run the tool again to confirm it.'}</p>
      {nothing && <p>Nothing else on record used it.</p>}
      {others.map((report) => <p key={report.report}>The report on {report.report} was made with it{report.passed ? ' and passed' : ''}.{report.now && ' It still counts at its gate.'}</p>)}
      {reached.decisions.map((item) => <p key={item.at} className="text-warning">{item.by} approved {item.gate} with it, {when(item.at)}.</p>)}
      {reached.forks.length > 0 && <p>Forks that still hold it: {reached.forks.join(', ')}</p>}
      {reached.lessons.length > 0 && <p>Lessons from a case that ended with it: {reached.lessons.join(', ')}</p>}
      {reached.chats.map((item) => (
        <p key={item.chat}>
          <button onClick={() => onOpenChat(item.chat, '')} className="text-gray-200 underline decoration-surface-overlay underline-offset-2 hover:decoration-current">A chat</button> read it{item.files.length > 0 ? ` and then wrote ${item.files.join(', ')}` : ''}.
        </p>
      ))}
      <p className="text-gray-500">These need another look. It does not say that they are wrong.</p>
    </div>
  );
}

function Draft({ draft, onLearn }: { draft: LessonText; onLearn: (by: string, text: LessonText) => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState(draft);
  const [by, setBy] = useState('');
  const [working, setWorking] = useState(false);
  if (!open) return <button className={BUTTON} onClick={() => setOpen(true)}>Draft a lesson from this</button>;
  const field = 'mt-1 w-full rounded-lg border border-surface-overlay bg-surface px-3 py-2 text-gray-200';
  return (
    <form className="space-y-3 rounded-xl border border-surface-overlay bg-surface-card px-4 py-3" onSubmit={(e) => { e.preventDefault(); setWorking(true); void onLearn(by, text).finally(() => setWorking(false)); }}>
      <p className="text-gray-400">The draft says only what the test showed. Correct it, above all what to do. The agent gets it when it works towards this gate.</p>
      {FIELDS.map(([name, label]) => (
        <label key={name} className="block text-gray-500">{label}
          <textarea required maxLength={600} rows={2} value={text[name]} onChange={(e) => setText({ ...text, [name]: e.target.value })} className={field} />
        </label>
      ))}
      <label className="block text-gray-500">Your name
        <input required value={by} onChange={(e) => setBy(e.target.value)} className={field} />
      </label>
      <div className="flex gap-2">
        <button type="submit" disabled={working} className={BUTTON}>Keep the lesson</button>
        <button type="button" onClick={() => setOpen(false)} className="px-3 py-1.5 text-gray-500 hover:text-gray-100">Cancel</button>
      </div>
    </form>
  );
}
