'use client';

import { useEffect, useState } from 'react';

export const FIELD = 'rounded-lg border border-surface-overlay bg-surface-card px-3 py-1.5 text-sm text-gray-100 placeholder:text-gray-600 focus:border-gray-700 focus:outline-none';
export const PLAIN = 'rounded-lg border border-surface-overlay bg-surface-card px-3.5 py-1.5 text-sm text-gray-200 hover:bg-surface-elevated disabled:opacity-50';
export const MAIN = 'rounded-lg bg-accent px-3.5 py-1.5 text-sm text-on-accent hover:bg-accent-hover disabled:opacity-50';
export const QUIET = 'text-sm text-gray-500 hover:text-gray-100 disabled:opacity-50';
/** One thing in a list. */
export const CARD = 'border-t border-surface-overlay pt-3 text-sm';
/** A form that was opened to add something. */
export const FORM = 'rounded-xl bg-surface-raised p-4 text-sm';

/** One page of the settings: what it is about, what went wrong, and what is in it. */
export function Page({ title, about, problem = '', loading = false, children }: {
  title: string;
  about: string;
  problem?: string;
  loading?: boolean;
  children: React.ReactNode;
}) {
  return (
    <>
      <h1 className="font-serif text-2xl text-gray-100">{title}</h1>
      <p className="mt-1 text-sm text-gray-500">{about}</p>
      {problem && <p role="alert" className="mt-4 whitespace-pre-wrap break-words rounded-xl bg-error/10 px-4 py-2.5 text-sm text-error">{problem}</p>}
      {loading && !problem ? <p className="mt-6 text-sm text-gray-500">Looking</p> : <div className="mt-8 space-y-10">{children}</div>}
    </>
  );
}

export function Group({ title, about, action, children }: { title: string; about?: string; action?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section>
      <div className="flex items-baseline justify-between gap-4">
        <h2 className="text-base font-semibold text-gray-100">{title}</h2>
        {action}
      </div>
      {about && <p className="mt-0.5 text-sm text-gray-500">{about}</p>}
      <div className="mt-3 space-y-3">{children}</div>
    </section>
  );
}

export function Row({ label, about, children }: { label: string; about?: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
      <span className="min-w-[14rem] flex-1">
        <span className="block text-sm text-gray-200">{label}</span>
        {about && <span className="block text-sm text-gray-500">{about}</span>}
      </span>
      {children}
    </div>
  );
}

export function Switch({ label, about, on, onChange }: { label: string; about?: string; on: boolean; onChange: (on: boolean) => void }) {
  return (
    <Row label={label} about={about}>
      <button
        role="switch"
        aria-checked={on}
        aria-label={label}
        onClick={() => onChange(!on)}
        className={`relative h-5 w-9 flex-shrink-0 rounded-full transition-colors ${on ? 'bg-accent' : 'bg-surface-overlay'}`}
      >
        <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white transition-all ${on ? 'left-[18px]' : 'left-0.5'}`} />
      </button>
    </Row>
  );
}

/** A number that is saved when the field is left. An empty field means no limit, where that exists. */
export function NumberField({ label, value, min, step = 1, empty, onSave }: {
  label: string;
  value: number | null;
  min: number;
  step?: number;
  empty?: string;
  onSave: (value: number | null) => void;
}) {
  const [text, setText] = useState('');
  const shown = value === null ? '' : String(value);
  useEffect(() => { setText(shown); }, [shown]);
  const save = () => {
    if (text.trim() === shown) return;
    const next = text.trim() === '' ? null : Number(text);
    if ((next === null && empty === undefined) || (next !== null && !(next >= min))) setText(shown);
    else onSave(next);
  };
  return (
    <input
      type="number"
      aria-label={label}
      min={min}
      step={step}
      value={text}
      placeholder={empty}
      onChange={(e) => setText(e.target.value)}
      onBlur={save}
      onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }}
      className={`w-32 ${FIELD}`}
    />
  );
}

/** Accept or reject what an agent proposed, or take back what was accepted. A no needs a reason. */
export function Decide({ accepted = false, needsName = false, onDecide }: {
  accepted?: boolean;
  needsName?: boolean;
  onDecide: (accept: boolean, why: string, by: string) => Promise<boolean>;
}) {
  const [what, setWhat] = useState<boolean | null>(null);
  const [why, setWhy] = useState('');
  const [by, setBy] = useState('');
  const [working, setWorking] = useState(false);
  const no = accepted ? 'Take back' : 'Reject';
  if (what === null) {
    return (
      <div className="flex gap-2">
        {!accepted && <button onClick={() => setWhat(true)} className={PLAIN}>Accept</button>}
        <button onClick={() => setWhat(false)} className={PLAIN}>{no}</button>
      </div>
    );
  }
  const submit = async () => {
    setWorking(true);
    const done = await onDecide(what, why, by);
    setWorking(false);
    if (done) setWhat(null);
  };
  return (
    <form onSubmit={(e) => { e.preventDefault(); void submit(); }} className="flex flex-wrap items-center gap-2">
      <input autoFocus required={!what} value={why} onChange={(e) => setWhy(e.target.value)} aria-label="Reason" placeholder={what ? 'A note, if you like' : 'Why not?'} className={`min-w-[12rem] flex-1 ${FIELD}`} />
      {needsName && <input required value={by} onChange={(e) => setBy(e.target.value)} aria-label="Your name" placeholder="Your name" className={`w-36 ${FIELD}`} />}
      <button disabled={working} className={MAIN}>{what ? 'Accept' : no}</button>
      <button type="button" onClick={() => setWhat(null)} className={QUIET}>Cancel</button>
    </form>
  );
}
