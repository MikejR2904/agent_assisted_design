'use client';

import { useEffect, useMemo, useState } from 'react';
import { clsx } from 'clsx';
import { agentChatApi } from '@/lib/agentChat/api';
import { toolName } from '@/lib/agentChat/gates';
import type { LogCall, LogEvent, LogTurn, RunLog } from '@/lib/agentChat/types';
import { Drawer, Tabs } from '@/components/shell/Shell';
import { when, who } from './TraceParts';

/** One run of a chat, or one log of the folder. */
export type Logged = { run: string; title: string } | { log: string; title: string };

const STEP = 200;
const BOX = 'max-h-80 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-surface-overlay bg-surface px-3 py-2 font-mono text-xs text-gray-300';
const FIELD = 'rounded-lg border border-surface-overlay bg-surface-card px-3 py-1.5 text-gray-200';

/** What the signed record holds, turn by turn and event by event. */
export function LogDrawer({ workspace, chat, logged, onClose }: { workspace: string; chat: string; logged: Logged; onClose: () => void }) {
  const [log, setLog] = useState<Partial<RunLog> & { events: LogEvent[] } | null>(null);
  const [problem, setProblem] = useState('');
  const [tab, setTab] = useState<'turns' | 'events'>('turns');
  const name = 'run' in logged ? logged.run : logged.log;
  const isRun = 'run' in logged;
  useEffect(() => {
    let left = false;
    (isRun ? agentChatApi.log(workspace, chat, name) : agentChatApi.folderLog(workspace, name))
      .then((found) => { if (!left) setLog(found); })
      .catch((err: Error) => { if (!left) setProblem(err.message); });
    return () => { left = true; };
  }, [workspace, chat, name, isRun]);

  return (
    <Drawer title={logged.title} width={860} onClose={onClose}>
      <div className="flex h-full flex-col text-sm">
        {problem && <p role="alert" className="mx-5 rounded-xl bg-error/10 px-4 py-2.5 text-error">{problem}</p>}
        {!log && !problem && <p className="px-5 text-gray-500">Reading the record</p>}
        {log?.turns && (
          <div className="flex items-center gap-4 px-5 pb-3">
            <Tabs tabs={[{ name: 'turns', label: 'Turn by turn' }, { name: 'events', label: 'Every event' }]} shown={tab} onShow={setTab} />
            <p className="min-w-0 truncate text-gray-500" title={log.run}>{when(log.at ?? '')}, {[log.status, log.reason].filter(Boolean).join(': ')}</p>
          </div>
        )}
        {log && (log.turns && tab === 'turns'
          ? <div className="flex-1 space-y-6 overflow-y-auto px-5 pb-10">{log.turns.map((turn) => <Turn key={turn.turn} turn={turn} sent={() => agentChatApi.logRequest(workspace, chat, name, turn.turn)} />)}</div>
          : <Events events={log.events} chains={isRun} />)}
      </div>
    </Drawer>
  );
}

const seconds = (ms: number | null) => (ms === null ? '' : `${(ms / 1000).toFixed(1)} s`);

function Turn({ turn, sent }: { turn: LogTurn; sent: () => Promise<{ request: unknown }> }) {
  const [request, setRequest] = useState('');
  const used = Object.entries(turn.usage).filter(([key, value]) => typeof value === 'number' && value > 0 && key !== 'reported_cost').map(([key, value]) => `${(value as number).toLocaleString()} ${key.replace(/_/g, ' ')}`);
  const cost = Number(turn.usage.reported_cost ?? 0);
  if (cost > 0) used.push(`USD ${cost.toFixed(4)} charged`);
  const show = () => {
    if (request) { setRequest(''); return; }
    void sent().then((found) => setRequest(JSON.stringify(found.request, null, 1))).catch((err: Error) => setRequest(err.message));
  };
  return (
    <section>
      <div className="flex items-baseline gap-3">
        <h3 className="text-base text-gray-100">Turn {turn.turn}</h3>
        <p className="min-w-0 flex-1 text-gray-500">{[turn.model, seconds(turn.ms), ...used, turn.reasoning > 0 && `${turn.reasoning.toLocaleString()} characters of reasoning, not shown`].filter(Boolean).join(', ')}</p>
        {turn.request && <button onClick={show} className="flex-shrink-0 text-gray-500 underline decoration-surface-overlay underline-offset-2 hover:text-gray-100">{request ? 'Hide what it was sent' : 'What it was sent'}</button>}
      </div>
      {request && <pre className={clsx(BOX, 'mt-2')}>{request}</pre>}
      {turn.failed.map((text) => <p key={text} className="mt-2 text-error">The model call failed. {text}</p>)}
      {turn.calls.map((call, index) => <Call key={index} call={call} />)}
      {turn.said && <p className="mt-2 whitespace-pre-wrap font-serif text-gray-200">{turn.said}</p>}
    </section>
  );
}

function Call({ call }: { call: LogCall }) {
  const about = String(call.arguments.path ?? call.arguments.command ?? '');
  const bad = call.status !== 'succeeded';
  return (
    <details className="mt-2 rounded-xl border border-surface-overlay bg-surface-card px-4 py-2.5">
      <summary className="cursor-pointer text-gray-200">
        {toolName(call.tool)} {about && <span className="break-all font-mono text-xs text-gray-400">{about}</span>}
        <span className={clsx('ml-2', bad ? 'text-error' : 'text-gray-500')}>{[call.status, seconds(call.ms)].filter(Boolean).join(', ')}</span>
      </summary>
      <div className="mt-3 space-y-3 text-gray-500">
        {call.decisions.map((item) => (
          <p key={item.at + item.answer}>{who(item.by || 'nobody')}: {item.answer}, {when(item.at)}{call.waited !== null && `, after ${seconds(call.waited)}`}</p>
        ))}
        {call.files.map((file) => (
          <p key={file.path}>{file.digest ? 'Wrote' : 'Deleted'} <span className="font-mono text-xs text-gray-300">{file.path}</span>{file.digest && <span className="font-mono text-xs"> {file.digest.slice(0, 12)}</span>}</p>
        ))}
        {Object.entries(call.arguments).map(([key, value]) => (
          <div key={key}>Given as {key}<pre className={clsx(BOX, 'mt-1')}>{typeof value === 'string' ? value : JSON.stringify(value, null, 1)}</pre></div>
        ))}
        {call.output && <div>Gave back<pre className={clsx(BOX, 'mt-1')}>{call.output}</pre></div>}
        {call.error && <div>Error<pre className={clsx(BOX, 'mt-1 text-error')}>{call.error}</pre></div>}
      </div>
    </details>
  );
}

function Events({ events, chains }: { events: LogEvent[]; chains: boolean }) {
  const [find, setFind] = useState('');
  const [chain, setChain] = useState('');
  const [most, setMost] = useState(STEP);
  const shown = useMemo(() => {
    const wanted = find.trim().toLowerCase();
    return events.filter((event) => (!chain || event.chain === chain) && (!wanted || `${event.type} ${event.payload}`.toLowerCase().includes(wanted)));
  }, [events, find, chain]);
  return (
    <>
      <div className="flex items-center gap-3 px-5 pb-3">
        <input value={find} onChange={(e) => setFind(e.target.value)} placeholder="Find in the events" aria-label="Find in the events" className={clsx(FIELD, 'min-w-0 flex-1')} />
        {chains && (
          <select value={chain} onChange={(e) => setChain(e.target.value)} aria-label="Which record" className={FIELD}>
            <option value="">Events and transcript</option>
            <option value="events">Events</option>
            <option value="transcript">Transcript</option>
          </select>
        )}
        <span className="flex-shrink-0 text-gray-500">{shown.length} of {events.length}</span>
      </div>
      <div className="flex-1 overflow-y-auto px-5 pb-10">
        {shown.slice(0, most).map((event) => (
          <details key={`${event.chain}-${event.n}`} className="border-b border-surface-overlay py-1.5">
            <summary className="flex cursor-pointer gap-3 text-gray-300">
              <time className="w-24 flex-shrink-0 text-gray-500" title={event.at}>{new Date(event.at).toLocaleTimeString()}</time>
              {chains && <span className="w-20 flex-shrink-0 text-gray-500">{event.chain}</span>}
              <span className="w-8 flex-shrink-0 text-right text-gray-500">{event.n}</span>
              <span className="min-w-0 truncate font-mono text-xs leading-5">{event.type}</span>
            </summary>
            <pre className={clsx(BOX, 'mt-1')}>{event.payload}</pre>
            <p className="my-1 break-all font-mono text-xs text-gray-500">hash {event.hash}</p>
          </details>
        ))}
        {shown.length > most && <button onClick={() => setMost(most + STEP)} className="mt-3 text-gray-500 hover:text-gray-100">Show more</button>}
      </div>
    </>
  );
}
