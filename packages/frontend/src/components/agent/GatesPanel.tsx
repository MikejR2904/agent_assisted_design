'use client';

import { Fragment, useEffect, useRef, useState } from 'react';
import { ChevronDown, ChevronRight, RefreshCw } from 'lucide-react';
import { clsx } from 'clsx';
import type { Gates } from '@/hooks/useGates';
import { agentChatApi } from '@/lib/agentChat/api';
import { chipNumbers, currentGate, gateName, limitOf, REPORT_STATES, stateOf, toolList, toolName, valueOf } from '@/lib/agentChat/gates';
import type { FlowGate, GateBoard, GateNumber, GateReport, Job } from '@/lib/agentChat/types';
import { IconButton } from '@/components/shell/Shell';
import { GateMark } from './FlowGates';
import { GateDecision } from './GateDecision';

interface GatesPanelProps {
  gates: Gates;
  /** The gate a person clicked on. Without one the current gate is open. */
  shown: string | null;
  onShow: (gate: string | null) => void;
  onAsk: (text: string) => void;
  onOpenFile: (path: string) => void;
  onChipDesign: () => void;
  /** Follow a number back to what it comes from. */
  onNumber: (report: string, number: string) => void;
  workspace: string;
}

/** The whole way from the specification to signoff: what each gate needs, has, opens and who decides. */
export function GatesPanel({ gates, shown, onShow, onAsk, onOpenFile, onChipDesign, onNumber, workspace }: GatesPanelProps) {
  const { board, problem, refresh, change } = gates;
  if (!board) {
    return <p className="p-8 text-center text-sm text-gray-500">{problem || 'Looking at the gates'}</p>;
  }
  const now = currentGate(board.gates);
  const open = board.gates.filter((gate) => gate.open).length;
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-3xl px-4 pb-12 pt-4">
        <div className="flex items-start gap-3">
          <div className="flex-1">
            <h1 className="font-serif text-2xl text-gray-100">From specification to chip</h1>
            <p className="mt-1 text-sm text-gray-500">
              {!board.in_force ? 'This is the plan. No gate holds in this folder.'
                : now ? `${open} of ${board.gates.length} gates ${open === 1 ? 'is' : 'are'} complete. Next is ${gateName(now)}. Only a person completes a gate.` : 'Every gate is complete.'}
            </p>
          </div>
          <IconButton label="Look again" onClick={refresh}><RefreshCw size={15} /></IconButton>
        </div>
        {!board.in_force && (
          <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl bg-surface-raised px-4 py-3 text-sm text-gray-400">
            <span className="min-w-[16rem] flex-1">Gates hold in a folder that has a specification, such as the chip design.</span>
            <button onClick={onChipDesign} className="rounded-lg border border-surface-overlay bg-surface-card px-3 py-1.5 text-gray-200 hover:bg-surface-elevated">New chat in the chip design</button>
          </div>
        )}
        {problem && <p role="alert" className="mt-4 rounded-xl bg-error/10 px-4 py-2.5 text-sm text-error">{problem}</p>}

        {board.next && <NextStep next={board.next} onAsk={onAsk} />}
        <ChipNumbers board={board} onNumber={onNumber} />

        <ol className="mt-8 border-t border-surface-overlay">
          {board.gates.map((gate, index) => (
            <Step
              key={gate.id}
              gate={gate}
              number={index + 1}
              board={board}
              now={gate === now && board.in_force}
              open={shown === null ? gate === now : shown === gate.id}
              onToggle={(opened) => onShow(opened ? gate.id : '')}
              change={change}
              onAsk={onAsk}
              onOpenFile={onOpenFile}
              onNumber={onNumber}
              workspace={workspace}
            />
          ))}
        </ol>

        {board.history.length > 0 && <History board={board} />}
      </div>
    </div>
  );
}

const WHO = { agent: 'Agent', person: 'You', nobody: 'Not possible yet' };

function NextStep({ next, onAsk }: { next: NonNullable<GateBoard['next']>; onAsk: (text: string) => void }) {
  return (
    <section className="mt-6">
      <h2 className="text-base font-semibold text-gray-100">What to do now</h2>
      <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
        {next.steps.map((step) => (
          <Fragment key={step.text}>
            <dt className={step.who === 'nobody' ? 'text-warning' : 'text-gray-500'}>{WHO[step.who]}</dt>
            <dd className="text-gray-300">{step.text.replace(/^[a-z](?=[a-z]* )/, (letter) => letter.toUpperCase())}</dd>
          </Fragment>
        ))}
      </dl>
      <div className="mt-3 flex flex-wrap gap-2">
        {['/chip-flow', next.skill].filter(Boolean).map((skill) => (
          <button key={skill} onClick={() => onAsk(skill)} className="rounded-lg border border-surface-overlay bg-surface-card px-3 py-1.5 text-sm text-gray-200 hover:bg-surface-elevated">
            {skill === '/chip-flow' ? 'Let the agent lead' : `Use ${skill}`}
          </button>
        ))}
      </div>
    </section>
  );
}

function ChipNumbers({ board, onNumber }: { board: GateBoard; onNumber: GatesPanelProps['onNumber'] }) {
  const numbers = chipNumbers(board.gates);
  if (numbers.length === 0) return null;
  return (
    <section className="mt-6">
      <h2 className="text-base font-semibold text-gray-100">Area, timing and power</h2>
      <table className="mt-1 w-full text-sm">
        <tbody>
          {numbers.map((number) => (
            <tr key={number.name} className="border-b border-surface-overlay">
              <td className="py-1.5 pl-0 text-gray-300">{number.name.replace(/^./, (letter) => letter.toUpperCase())}</td>
              <td className={clsx('px-2 py-1.5 text-right', tone(number))}><Value number={number} report={number.report} inForce={board.in_force} onNumber={onNumber} /></td>
              <td className="w-28 py-1.5 pr-0 sm:w-40 text-right text-gray-500">{limitOf(number)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {board.note && <p className="mt-3 text-xs text-gray-500">{board.note}</p>}
    </section>
  );
}

/** A value, which can be followed back where gates hold. */
function Value({ number, report, inForce, onNumber }: { number: GateNumber; report: string; inForce: boolean; onNumber: GatesPanelProps['onNumber'] }) {
  if (!inForce) return <>{valueOf(number)}</>;
  return (
    <button onClick={() => onNumber(report, number.name)} title="Where it comes from" className="hover:underline">
      {valueOf(number)}{number.good === false && <span className="ml-2 text-gray-500 underline decoration-surface-overlay underline-offset-2">Why?</span>}
    </button>
  );
}

const tone = ({ good, waived, value }: GateNumber) =>
  value === null ? 'text-gray-500' : good === false ? (waived ? 'text-warning' : 'text-error') : good ? 'text-success' : 'text-gray-200';

function request(gate: FlowGate, number: number): string {
  const missing = gate.reports.filter((report) => report.state !== 'good').map((report) => report.name);
  const what = gate.state === 'sent back' ? `I sent it back: ${gate.why}.` : `These reports are not good yet: ${missing.join(', ')}.`;
  return `Work on gate ${number}, ${gateName(gate)}. ${what} Say first what you need from me.`;
}

/** What whoever signs now takes for granted too. It does not keep the gate shut. */
function Assumed({ items }: { items: GateBoard['assumed'] }) {
  return (
    <div className="space-y-1 text-sm">
      <p className="text-gray-500">Taken for granted and not shown. Settle these under Settings, Learning.</p>
      {items.map((item) => (
        <p key={item.id} className="text-gray-300">
          {item.id}: {item.text}{item.status === 'broken' && <span className="text-error"> This is wrong.</span>}
        </p>
      ))}
    </div>
  );
}

interface StepProps {
  gate: FlowGate;
  number: number;
  board: GateBoard;
  now: boolean;
  open: boolean;
  onToggle: (open: boolean) => void;
  change: Gates['change'];
  onAsk: (text: string) => void;
  onOpenFile: (path: string) => void;
  onNumber: GatesPanelProps['onNumber'];
  workspace: string;
}

function Step({ gate, number, board, now, open, onToggle, change, onAsk, onOpenFile, onNumber, workspace }: StepProps) {
  const alert = gate.state === 'needs a person' || gate.state === 'sent back';
  const missing = gate.reports.filter((report) => report.state !== 'good');
  return (
    <li className="relative border-b border-surface-overlay pl-6">
      <span className="absolute left-0 top-[0.95rem]"><GateMark gate={gate} number={number} now={now} /></span>
      <button onClick={() => onToggle(!open)} aria-expanded={open} className="group flex w-full items-center gap-3 py-3 text-left">
        <span className="min-w-0 flex-1">
          <span className="text-base text-gray-100 group-hover:underline group-hover:underline-offset-4">{gateName(gate)}</span>
          <span className="block text-sm text-gray-500">Goal: {gate.title.replace(/^./, (letter) => letter.toLowerCase())}</span>
        </span>
        <span className={clsx('text-sm', gate.open ? 'text-success' : alert ? 'text-warning' : 'text-gray-500')}>{stateOf(gate, board.gates)}</span>
        {open ? <ChevronDown size={15} className="text-gray-500" /> : <ChevronRight size={15} className="text-gray-500" />}
      </button>
      {open && (
        <div className="space-y-5 pb-6">
          {gate.state === 'sent back' && <p className="rounded-xl bg-warning/10 px-4 py-2.5 text-sm text-gray-200">Sent back: {gate.why}</p>}
          {gate.state === 'needs a person' && gate.why && <p className="text-sm text-warning">Signed before, but {gate.why}.</p>}
          <p className="text-sm text-gray-300">{gate.asks}</p>
          {gate.reports.map((report) => (
            <Report
              key={report.name}
              report={report}
              board={board}
              waits={board.gates.some((item) => !item.lets_run && item.opens.includes(report.tool))}
              change={change}
              onOpenFile={onOpenFile}
              onNumber={onNumber}
              workspace={workspace}
            />
          ))}
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            <dt className="text-gray-500">{gate.lets_run ? 'Opens' : 'Then opens'}</dt>
            <dd className="text-gray-300">{toolList(gate.opens)}</dd>
            {gate.locks.length > 0 && <><dt className="text-gray-500">{gate.open ? 'Locks' : 'Then locks'}</dt><dd className="text-gray-300">{toolList(gate.locks)}</dd></>}
            {gate.decision && (
              <>
                <dt className="text-gray-500">Decided</dt>
                <dd className="text-gray-300">
                  {gate.decision.approved ? 'Completed' : 'Sent back'} by {gate.decision.by}, {new Date(gate.decision.at).toLocaleString()}
                  {gate.decision.approved && gate.decision.reason && `: ${gate.decision.reason}`}
                  {Object.entries(gate.decision.waived).map(([name, why]) => <span key={name} className="block text-warning">Exception for {name}: {why}</span>)}
                </dd>
              </>
            )}
          </dl>
          {gate.decision?.approved && Object.keys(gate.decision.review).length > 0 && (
            <details className="text-sm">
              <summary className="cursor-pointer text-gray-500">What {gate.decision.by} checked</summary>
              <dl className="mt-2 space-y-2">
                {Object.entries(gate.decision.review).map(([id, item]) => (
                  <div key={id}><dt className="text-gray-500">{item.asks}</dt><dd className="text-gray-300">{item.answer}</dd></div>
                ))}
              </dl>
            </details>
          )}
          {gate.lets_run && !gate.open && <p className="text-sm text-gray-500">{toolList(gate.opens).replace(/^./, (letter) => letter.toUpperCase())} may run already. No later gate can be signed before this one.</p>}
          {now && board.assumed.length > 0 && <Assumed items={board.assumed} />}
          <GateDecision key={gate.digest} gate={gate} change={change} onOpenFile={onOpenFile} />
          {now && (missing.length > 0 || gate.state === 'sent back') && (
            <button onClick={() => onAsk(request(gate, number))} className="text-sm text-accent hover:underline">
              {gate.state === 'sent back' ? 'Ask Nailong to work on the reason' : 'Ask Nailong to work on what is missing'}
            </button>
          )}
        </div>
      )}
    </li>
  );
}

function Report({ report, board, waits, change, onOpenFile, onNumber, workspace }: {
  report: GateReport;
  board: GateBoard;
  /** The gate that opens its tool is still shut. */
  waits: boolean;
  change: Gates['change'];
  onOpenFile: (path: string) => void;
  onNumber: GatesPanelProps['onNumber'];
  workspace: string;
}) {
  const inForce = board.in_force;
  const made = report.state !== 'missing' && report.state !== 'planned';
  return (
    <div className="text-sm">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 py-1.5">
        <span className="font-semibold text-gray-100">{report.name.replace(/^./, (letter) => letter.toUpperCase())}</span>
        <span className="text-gray-500" title={report.in_chat ? undefined : 'The agent of a chat cannot run this tool yet.'}>
          {toolName(report.tool)}{inForce && !report.in_chat && ', not connected yet'}
        </span>
        <span className={clsx('ml-auto', report.state === 'good' ? 'text-success' : report.state === 'limit' || report.state === 'touched' ? 'text-error' : made ? 'text-warning' : 'text-gray-500')}>
          {REPORT_STATES[report.state]}
        </span>
        {made && <button onClick={() => onOpenFile(report.file)} className="text-gray-500 hover:text-gray-100">View</button>}
      </div>
      {made && report.text && <p className="pb-2 text-gray-400">{report.text}</p>}
      {report.doubt && <p className="pb-2 text-warning">Look again: {report.doubt}.</p>}
      {inForce && report.not_here.length > 0 && !waits && report.state !== 'good' && (
        <Elsewhere report={report} job={board.jobs.find((job) => job.tool === report.tool && job.fits)} change={change} workspace={workspace} />
      )}
      <table className="w-full border-t border-surface-overlay">
        <tbody>
          {report.numbers.map((number) => (
            <tr key={number.name} className="border-b border-surface-overlay last:border-0">
              <td className="py-1.5 pl-0 text-gray-400">{number.name}{number.waived && <span className="text-warning"> (exception)</span>}</td>
              <td className={clsx('px-2 py-1.5 text-right', tone(number))}><Value number={number} report={report.name} inForce={inForce} onNumber={onNumber} /></td>
              <td className="w-28 py-1.5 pr-0 sm:w-40 text-right text-gray-500" title={`From: ${number.source}`}>{limitOf(number)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** For a tool that is not installed here: take the work to a computer that has it, and bring back what it says. */
function Elsewhere({ report, job, change, workspace }: { report: GateReport; job: Job | undefined; change: Gates['change']; workspace: string }) {
  const file = useRef<HTMLInputElement>(null);
  const [working, setWorking] = useState(false);
  const run = async (work: (workspace: string) => Promise<GateBoard>) => { setWorking(true); await change(work); setWorking(false); };
  const button = 'rounded-lg border border-surface-overlay px-3 py-1 text-gray-200 hover:bg-surface-elevated disabled:opacity-50';
  return (
    <div className="border-t border-surface-overlay py-3 text-gray-400">
      <p>
        {report.not_here.join(' and ')} {report.not_here.length === 1 ? 'is' : 'are'} not installed on this computer.{' '}
        {job ? <>Unpack job {job.id} on one that has it, run <code className="text-gray-200">python3 run.py</code> there, and bring result-{job.id}.zip back. You answer for where the result comes from.</>
          : 'The work can go to one that has it, such as the lab server.'}
      </p>
      <div className="mt-2 flex flex-wrap gap-2">
        {!job ? (
          <button disabled={working} onClick={() => void run((folder) => agentChatApi.makeJob(folder, report.tool))} className={button}>Pack the job</button>
        ) : (
          <>
            <a href={agentChatApi.jobFile(workspace, job.id)} download className={button}>Download the job</a>
            <button disabled={working} onClick={() => file.current?.click()} className={button}>{working ? 'Checking the result' : 'Bring the result back'}</button>
            <input
              ref={file}
              type="file"
              accept=".zip"
              aria-label={`Result of job ${job.id}`}
              className="hidden"
              onChange={(e) => {
                const chosen = e.target.files?.[0];
                e.target.value = '';
                if (chosen) void run((folder) => agentChatApi.jobBack(folder, chosen));
              }}
            />
          </>
        )}
      </div>
    </div>
  );
}

function History({ board }: { board: GateBoard }) {
  const [all, setAll] = useState(false);
  useEffect(() => { setAll(false); }, [board]);
  return (
    <section className="mt-6">
      <h2 className="text-base font-semibold text-gray-100">What happened at the gates</h2>
      <ul className="mt-2 space-y-1 text-sm">
        {board.history.slice(0, all ? undefined : 6).map((item, index) => (
          <li key={index} className="flex gap-3">
            <time className="w-40 flex-shrink-0 text-gray-500">{new Date(item.at).toLocaleString()}</time>
            <span className={item.good ? 'text-gray-300' : 'text-warning'}>{item.text}</span>
          </li>
        ))}
      </ul>
      {!all && board.history.length > 6 && <button onClick={() => setAll(true)} className="mt-2 text-sm text-gray-500 hover:text-gray-100">Show {board.history.length - 6} more</button>}
    </section>
  );
}
