'use client';

import { useEffect, useState } from 'react';
import { ChevronDown, ChevronRight, RefreshCw } from 'lucide-react';
import { clsx } from 'clsx';
import type { Gates } from '@/hooks/useGates';
import { chipNumbers, currentGate, gateName, limitOf, REPORT_STATES, stateOf, toolList, toolName, valueOf } from '@/lib/agentChat/gates';
import type { FlowGate, GateBoard, GateNumber, GateReport } from '@/lib/agentChat/types';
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
}

/** The whole way from the specification to signoff: what each gate needs, has, opens and who decides. */
export function GatesPanel({ gates, shown, onShow, onAsk, onOpenFile, onChipDesign }: GatesPanelProps) {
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
                : now ? `${open} of ${board.gates.length} gates ${open === 1 ? 'is' : 'are'} open. The work is at ${gateName(now)}.` : 'Every gate is open.'}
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

        <ChipNumbers board={board} />

        <ol className="mt-6">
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
            />
          ))}
        </ol>

        {board.history.length > 0 && <History board={board} />}
      </div>
    </div>
  );
}

function ChipNumbers({ board }: { board: GateBoard }) {
  const numbers = chipNumbers(board.gates);
  if (numbers.length === 0) return null;
  return (
    <section className="mt-6">
      <h2 className="text-sm text-gray-500">Area, timing and power</h2>
      <dl className="mt-2 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
        {numbers.map((number) => (
          <div key={number.name}>
            <dt className="text-xs text-gray-500">{number.name.replace(/^./, (letter) => letter.toUpperCase())}</dt>
            <dd className={clsx('text-base', tone(number))}>{valueOf(number)}</dd>
            <dd className="text-xs text-gray-500">{limitOf(number)}</dd>
          </div>
        ))}
      </dl>
      {board.note && <p className="mt-3 text-xs text-gray-500">{board.note}</p>}
    </section>
  );
}

const tone = ({ good, waived, value }: GateNumber) =>
  value === null ? 'text-gray-500' : good === false ? (waived ? 'text-warning' : 'text-error') : good ? 'text-success' : 'text-gray-200';

function request(gate: FlowGate, number: number): string {
  const missing = gate.reports.filter((report) => report.state !== 'good').map((report) => report.name);
  const what = gate.state === 'sent back' ? `I sent it back: ${gate.why}.` : `These reports are not good yet: ${missing.join(', ')}.`;
  return `Work on gate ${number}, ${gateName(gate)}. ${what} Say first what you need from me.`;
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
}

function Step({ gate, number, board, now, open, onToggle, change, onAsk, onOpenFile }: StepProps) {
  const last = number === board.gates.length;
  const alert = gate.state === 'needs a person' || gate.state === 'sent back';
  const missing = gate.reports.filter((report) => report.state !== 'good');
  return (
    <li className="relative pb-3 pl-10">
      {!last && <span className={clsx('absolute bottom-0 left-3 top-8 w-px', gate.open ? 'bg-success/50' : 'bg-surface-overlay')} />}
      <span className="absolute left-0 top-1.5"><GateMark gate={gate} number={number} now={now} /></span>
      <button onClick={() => onToggle(!open)} aria-expanded={open} className="flex w-full items-center gap-3 rounded-lg px-2 py-1.5 text-left hover:bg-surface-raised">
        <span className="min-w-0 flex-1">
          <span className="text-base text-gray-100">{gateName(gate)}</span>
          <span className="block text-sm text-gray-500">Goal: {gate.title.replace(/^./, (letter) => letter.toLowerCase())}</span>
        </span>
        <span className={clsx('text-sm', gate.open ? 'text-success' : alert ? 'text-warning' : 'text-gray-500')}>{stateOf(gate, board.gates)}</span>
        {open ? <ChevronDown size={15} className="text-gray-500" /> : <ChevronRight size={15} className="text-gray-500" />}
      </button>
      {open && (
        <div className="space-y-4 px-2 pb-4 pt-2">
          {gate.state === 'sent back' && <p className="rounded-xl bg-warning/10 px-4 py-2.5 text-sm text-gray-200">Sent back: {gate.why}</p>}
          {gate.state === 'needs a person' && gate.why && <p className="text-sm text-warning">Signed before, but {gate.why}.</p>}
          <p className="font-serif text-base italic text-gray-300">{gate.asks}</p>
          {gate.reports.map((report) => (
            <Report key={report.name} report={report} inForce={board.in_force} onOpenFile={onOpenFile} />
          ))}
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            <dt className="text-gray-500">Then opens</dt>
            <dd className="text-gray-300">{toolList(gate.opens)}</dd>
            {gate.locks.length > 0 && <><dt className="text-gray-500">Then locks</dt><dd className="text-gray-300">{toolList(gate.locks)}</dd></>}
            {gate.decision && (
              <>
                <dt className="text-gray-500">Decided</dt>
                <dd className="text-gray-300">
                  {gate.decision.approved ? 'Approved' : 'Sent back'} by {gate.decision.by}, {new Date(gate.decision.at).toLocaleString()}
                  {gate.decision.approved && gate.decision.reason && `: ${gate.decision.reason}`}
                  {Object.entries(gate.decision.waived).map(([name, why]) => <span key={name} className="block text-warning">Exception for {name}: {why}</span>)}
                </dd>
              </>
            )}
          </dl>
          <GateDecision key={gate.digest} gate={gate} change={change} />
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

function Report({ report, inForce, onOpenFile }: { report: GateReport; inForce: boolean; onOpenFile: (path: string) => void }) {
  const made = report.state !== 'missing' && report.state !== 'planned';
  return (
    <div className="overflow-hidden rounded-xl border border-surface-overlay bg-surface-card text-sm">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5">
        <span className="text-gray-100">{report.name.replace(/^./, (letter) => letter.toUpperCase())}</span>
        <span className="text-gray-500" title={report.in_chat ? undefined : 'The agent of a chat cannot run this tool yet.'}>
          {toolName(report.tool)}{inForce && !report.in_chat && ', not connected yet'}
        </span>
        <span className={clsx('ml-auto', report.state === 'good' ? 'text-success' : report.state === 'limit' || report.state === 'touched' ? 'text-error' : made ? 'text-warning' : 'text-gray-500')}>
          {REPORT_STATES[report.state]}
        </span>
        {made && <button onClick={() => onOpenFile(report.file)} className="text-gray-500 hover:text-gray-100">View</button>}
      </div>
      {made && report.text && <p className="px-4 pb-2.5 text-gray-400">{report.text}</p>}
      <table className="w-full border-t border-surface-overlay">
        <tbody>
          {report.numbers.map((number) => (
            <tr key={number.name} className="border-b border-surface-overlay last:border-0">
              <td className="px-4 py-1.5 text-gray-400">{number.name}{number.waived && <span className="text-warning"> (exception)</span>}</td>
              <td className={clsx('px-2 py-1.5 text-right', tone(number))}>{valueOf(number)}</td>
              <td className="px-4 py-1.5 text-right text-gray-500" title={`From: ${number.source}`}>{limitOf(number)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function History({ board }: { board: GateBoard }) {
  const [all, setAll] = useState(false);
  useEffect(() => { setAll(false); }, [board]);
  return (
    <section className="mt-6">
      <h2 className="text-sm text-gray-500">What happened at the gates</h2>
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
