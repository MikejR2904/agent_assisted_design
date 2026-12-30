'use client';

import { useEffect, useId, useState } from 'react';
import { splitModel, type Offer, type Service } from '@/lib/agentChat/settings';
import { FIELD } from './controls';

interface ModelChoiceProps {
  label: string;
  /** SERVICE:MODEL, or nothing where ``none`` says what that means. */
  value: string;
  services: Service[];
  offers: Record<string, Offer[]>;
  none?: string;
  onChoose: (reference: string) => void;
}

/** A service and one of its models. It counts when both are there and the field is left. */
export function ModelChoice({ label, value, services, offers, none, onChoose }: ModelChoiceProps) {
  const list = useId();
  const now = splitModel(value, services);
  const known = value === '' ? '' : now.service || services[0]?.name || '';
  const [service, setService] = useState(known);
  const [model, setModel] = useState(now.model);
  useEffect(() => { setService(known); setModel(now.model); }, [known, now.model]);

  const names = [...new Set([
    ...(services.find((item) => item.name === service)?.models ?? []),
    ...(offers[service] ?? []).map((offer) => offer.model),
  ])];
  const save = (typed: string) => {
    const next = typed.trim();
    if (service && next && `${service}:${next}` !== value) onChoose(`${service}:${next}`);
  };
  return (
    <span className="flex min-w-0 flex-wrap gap-2">
      <select
        aria-label={`${label}: service`}
        value={service}
        onChange={(e) => {
          setService(e.target.value);
          setModel('');
          if (e.target.value === '' && value !== '') onChoose('');
        }}
        className={`w-36 ${FIELD}`}
      >
        {none !== undefined && <option value="">{none}</option>}
        {services.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}
      </select>
      {service && (
        <>
          <input
            aria-label={`${label}: model`}
            required
            value={model}
            list={list}
            placeholder="Name of the model"
            onChange={(e) => setModel(e.target.value)}
            onBlur={(e) => save(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); e.currentTarget.blur(); } }}
            className={`w-64 ${FIELD}`}
          />
          <datalist id={list}>{names.map((name) => <option key={name} value={name} />)}</datalist>
        </>
      )}
    </span>
  );
}
