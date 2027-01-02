'use client';

import { useState } from 'react';
import type { Gates } from '@/hooks/useGates';
import { agentChatApi } from '@/lib/agentChat/api';
import { limitOf, valueOf } from '@/lib/agentChat/gates';
import type { FlowGate } from '@/lib/agentChat/types';

const FIELD = 'w-full rounded-lg border border-surface-overlay bg-surface px-3 py-1.5 text-sm text-gray-100 placeholder:text-gray-600 focus:border-gray-700 focus:outline-none';
const PLAIN = 'rounded-lg border border-surface-overlay bg-surface-card px-3.5 py-1.5 text-sm text-gray-200 hover:bg-surface-elevated';
const MAIN = 'rounded-lg bg-accent px-3.5 py-1.5 text-sm text-on-accent hover:bg-accent-hover disabled:opacity-50';

const SHORTEST_ANSWER = 20;
const FILES_SHOWN = 6;

interface Draft { what: 'approve' | 'back' | null; reason: string; excuses: Record<string, string>; answers: Record<string, string> }
const EMPTY: Draft = { what: null, reason: '', excuses: {}, answers: {} };
// A review leads to the files and back, so what is written stays until the state of the gate changes.
const drafts = new Map<string, Draft>();

/** Review a gate and complete it, or send it back. Signing takes the passphrase of a role, which no agent has. */
export function GateDecision({ gate, change, onOpenFile }: { gate: FlowGate; change: Gates['change']; onOpenFile: (path: string) => void }) {
  const [draft, setDraft] = useState<Draft>(() => drafts.get(gate.digest) ?? EMPTY);
  const { what, reason, excuses, answers } = draft;
  const edit = (given: Partial<Draft>) => {
    const next = { ...draft, ...given };
    drafts.set(gate.digest, next);
    setDraft(next);
  };
  const [role, setRole] = useState(gate.signers.find((item) => item.has_key)?.role ?? gate.signers[0]?.role ?? '');
  const [phrase, setPhrase] = useState('');
  const [working, setWorking] = useState(false);

  const missed = gate.reports.flatMap((report) => report.numbers.filter((number) => number.good === false && !number.waived));
  const ready = gate.reports.every((report) => report.state === 'good' || report.state === 'limit');
  const decidable = gate.state !== 'waits' && gate.state !== 'planned';
  const mayApprove = decidable && ready && !gate.open;
  const mayGoBack = decidable && gate.state !== 'sent back' && (gate.open || ready);
  if (!mayApprove && !mayGoBack) {
    return <p className="text-sm text-gray-500">Signed by {gate.signers.map((item) => item.role).join(' or ')}, once every report is there.</p>;
  }

  const hasKey = gate.signers.find((item) => item.role === role)?.has_key ?? false;
  const close = () => { drafts.delete(gate.digest); setDraft(EMPTY); setPhrase(''); };
  const submit = async () => {
    setWorking(true);
    const done = await change((workspace) => hasKey
      ? agentChatApi.decideGate(workspace, { gate: gate.id, role, passphrase: phrase, state: gate.digest, approved: what === 'approve', waived: what === 'approve' ? excuses : {}, reason, answers: what === 'approve' ? answers : {} })
      : agentChatApi.gateKey(workspace, role, phrase));
    setWorking(false);
    if (done && hasKey) close();
  };

  if (what === null) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        {mayApprove && <button onClick={() => edit({ what: 'approve' })} className={MAIN}>{missed.length > 0 ? 'Review with exceptions' : 'Review and sign'}</button>}
        {mayGoBack && <button onClick={() => edit({ what: 'back' })} className={PLAIN}>{gate.open ? 'Open it for changes again' : 'Send back'}</button>}
        <span className="text-sm text-gray-500">Signed by {gate.signers.map((item) => item.role).join(' or ')}</span>
      </div>
    );
  }
  return (
    <form onSubmit={(e) => { e.preventDefault(); void submit(); }} className="space-y-3 rounded-xl bg-surface-raised p-4 text-sm">
      {what === 'back' ? <p className="text-gray-100">Why does it go back?</p> : (
        <>
          <p className="text-gray-400">Good reports are not enough. Look at the files, then answer each question in your own words. Your answers are signed with the gate.</p>
          {gate.since && (
            <p className="text-gray-400">
              {gate.since.files.length > 0 ? 'Changed' : 'No file changed'} since it was last approved on {new Date(gate.since.at).toLocaleString()}{gate.since.files.length > 0 ? ': ' : '.'}
              <Files paths={gate.since.files} onOpenFile={onOpenFile} />
            </p>
          )}
          {gate.review.map((point) => (
            <div key={point.id} className="space-y-1">
              <p id={`review-${gate.id}-${point.id}`} className="text-gray-100">{point.asks}</p>
              {point.look.length > 0 && <p><Files paths={point.look} onOpenFile={onOpenFile} /></p>}
              <textarea
                required
                minLength={SHORTEST_ANSWER}
                rows={2}
                value={answers[point.id] ?? ''}
                onChange={(e) => edit({ answers: { ...answers, [point.id]: e.target.value } })}
                aria-labelledby={`review-${gate.id}-${point.id}`}
                placeholder="What you looked at and what you found"
                className={FIELD}
              />
            </div>
          ))}
        </>
      )}
      {what === 'approve' && missed.map((number) => (
        <label key={number.name} className="block text-gray-400">
          {number.name} is {valueOf(number)} and must be {limitOf(number)}. Why is that acceptable?
          <input required value={excuses[number.name] ?? ''} onChange={(e) => edit({ excuses: { ...excuses, [number.name]: e.target.value } })} className={`mt-1 ${FIELD}`} />
        </label>
      ))}
      {what === 'approve' && <p className="text-gray-100">{gate.asks} Say why this is enough to complete the gate.</p>}
      <textarea
        value={reason}
        onChange={(e) => edit({ reason: e.target.value })}
        required
        rows={2}
        aria-label="Reason"
        placeholder={what === 'back' ? 'What has to change' : 'Why this is enough, and what remains a risk'}
        className={FIELD}
      />
      <div className="flex flex-wrap items-center gap-2">
        {gate.signers.length > 1 ? (
          <select value={role} onChange={(e) => setRole(e.target.value)} aria-label="Sign as" className={`${FIELD} !w-auto`}>
            {gate.signers.map((item) => <option key={item.role} value={item.role}>{item.role}</option>)}
          </select>
        ) : <span className="text-gray-400">Sign as {role}</span>}
        <input
          type="password"
          autoComplete="off"
          required
          minLength={hasKey ? undefined : 8}
          value={phrase}
          onChange={(e) => setPhrase(e.target.value)}
          aria-label="Passphrase"
          placeholder={hasKey ? 'Passphrase' : 'Choose a passphrase, 8 characters or more'}
          className={`${FIELD} !w-auto min-w-[14rem] flex-1`}
        />
      </div>
      {!hasKey && (
        <p className="text-gray-500">
          Nobody signs as {role} in this project yet. Choose a passphrase to make the key, or enter the one you use for {role} in another project. It cannot be recovered.
        </p>
      )}
      <div className="flex gap-2">
        <button disabled={working} className={MAIN}>{!hasKey ? 'Set up the key' : what === 'approve' ? 'Sign and complete the gate' : 'Sign and send back'}</button>
        <button type="button" onClick={close} className={PLAIN}>Cancel</button>
      </div>
    </form>
  );
}

function Files({ paths, onOpenFile }: { paths: string[]; onOpenFile: (path: string) => void }) {
  return (
    <>
      {paths.slice(0, FILES_SHOWN).map((path) => (
        <button key={path} type="button" onClick={() => onOpenFile(path)} className="mr-3 text-left text-accent hover:underline">{path}</button>
      ))}
      {paths.length > FILES_SHOWN && <span className="text-gray-500">and {paths.length - FILES_SHOWN} more</span>}
    </>
  );
}
