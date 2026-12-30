'use client';

import { useState } from 'react';
import type { Gates } from '@/hooks/useGates';
import { agentChatApi } from '@/lib/agentChat/api';
import { limitOf, valueOf } from '@/lib/agentChat/gates';
import type { FlowGate } from '@/lib/agentChat/types';

const FIELD = 'w-full rounded-lg border border-surface-overlay bg-surface px-3 py-1.5 text-sm text-gray-100 placeholder:text-gray-600 focus:border-gray-700 focus:outline-none';
const PLAIN = 'rounded-lg border border-surface-overlay bg-surface-card px-3.5 py-1.5 text-sm text-gray-200 hover:bg-surface-elevated';
const MAIN = 'rounded-lg bg-accent px-3.5 py-1.5 text-sm text-on-accent hover:bg-accent-hover disabled:opacity-50';

/** Approve a gate or send it back. Signing takes the passphrase of a role, which no agent has. */
export function GateDecision({ gate, change }: { gate: FlowGate; change: Gates['change'] }) {
  const [what, setWhat] = useState<'approve' | 'back' | null>(null);
  const [role, setRole] = useState(gate.signers.find((item) => item.has_key)?.role ?? gate.signers[0]?.role ?? '');
  const [phrase, setPhrase] = useState('');
  const [reason, setReason] = useState('');
  const [excuses, setExcuses] = useState<Record<string, string>>({});
  const [working, setWorking] = useState(false);

  if (gate.signers.length === 0) return <p className="text-sm text-gray-500">This gate opens by itself when its reports are good.</p>;
  const missed = gate.reports.flatMap((report) => report.numbers.filter((number) => number.good === false && !number.waived));
  const ready = gate.reports.every((report) => report.state === 'good' || report.state === 'limit');
  const decidable = gate.state !== 'waits' && gate.state !== 'planned';
  const mayApprove = decidable && ready && !gate.open;
  const mayGoBack = decidable && gate.state !== 'sent back' && (gate.open || ready);
  if (!mayApprove && !mayGoBack) {
    return <p className="text-sm text-gray-500">Signed by {gate.signers.map((item) => item.role).join(' or ')}, once every report is there.</p>;
  }

  const hasKey = gate.signers.find((item) => item.role === role)?.has_key ?? false;
  const close = () => { setWhat(null); setPhrase(''); setReason(''); setExcuses({}); };
  const submit = async () => {
    setWorking(true);
    const done = await change((workspace) => hasKey
      ? agentChatApi.decideGate(workspace, { gate: gate.id, role, passphrase: phrase, state: gate.digest, approved: what === 'approve', waived: what === 'approve' ? excuses : {}, reason })
      : agentChatApi.gateKey(workspace, role, phrase));
    setWorking(false);
    if (done && hasKey) close();
  };

  if (what === null) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        {mayApprove && <button onClick={() => setWhat('approve')} className={MAIN}>{missed.length > 0 ? 'Approve with exceptions' : 'Approve'}</button>}
        {mayGoBack && <button onClick={() => setWhat('back')} className={PLAIN}>{gate.open ? 'Open it for changes again' : 'Send back'}</button>}
        <span className="text-sm text-gray-500">Signed by {gate.signers.map((item) => item.role).join(' or ')}</span>
      </div>
    );
  }
  return (
    <form onSubmit={(e) => { e.preventDefault(); void submit(); }} className="space-y-3 rounded-xl border border-surface-overlay bg-surface-raised p-4 text-sm">
      <p className="text-gray-100">{what === 'back' ? 'Why does it go back?' : gate.asks}</p>
      {what === 'approve' && missed.map((number) => (
        <label key={number.name} className="block text-gray-400">
          {number.name} is {valueOf(number)} and must be {limitOf(number)}. Why is that acceptable?
          <input required value={excuses[number.name] ?? ''} onChange={(e) => setExcuses({ ...excuses, [number.name]: e.target.value })} className={`mt-1 ${FIELD}`} />
        </label>
      ))}
      <textarea
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        required={what === 'back'}
        rows={2}
        aria-label="Reason"
        placeholder={what === 'back' ? 'What has to change' : 'What you checked (optional)'}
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
        <button disabled={working} className={MAIN}>{!hasKey ? 'Set up the key' : what === 'approve' ? 'Sign and approve' : 'Sign and send back'}</button>
        <button type="button" onClick={close} className={PLAIN}>Cancel</button>
      </div>
    </form>
  );
}
