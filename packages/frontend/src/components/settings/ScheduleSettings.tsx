'use client';

import { useState } from 'react';
import { useSettings } from '@/hooks/useSettings';
import { CARD, FIELD, Group, MAIN, Page, QUIET, Switch } from './controls';

const MODES: Record<string, string> = {
  plan: 'Only look and report',
  'accept-edits': 'Change files too',
};

/** Messages that Nailong sends to itself at set times. */
export function ScheduleSettings({ workspace, onOpenChat }: { workspace: string; onOpenChat: (id: string, title: string) => void }) {
  const { data, problem, change } = useSettings('schedules', workspace);
  const [prompt, setPrompt] = useState('');
  const [when, setWhen] = useState('weekdays 08:00');
  const [mode, setMode] = useState('plan');
  const [usd, setUsd] = useState('0.50');
  const add = async () => {
    if (await change('schedule', { prompt, when, mode, usd: Number(usd) })) setPrompt('');
  };
  return (
    <Page
      title="Schedules"
      about={`Work that Nailong does in this folder at set times, each time in a new chat. Nobody is there to answer, so whatever needs you is declined. It runs only while Nailong runs on this computer, and a time that was missed is made up for once. A run ends after ${data?.minutes ?? 30} minutes.`}
      problem={problem}
      loading={!data}
    >
      {data && data.schedules.length > 0 && (
        <div className="space-y-3">
          {data.schedules.map((item) => (
            <div key={item.id} className={CARD}>
              <Switch
                label={item.when.replace(/^./, (letter) => letter.toUpperCase())}
                about={`${MODES[item.mode] ?? item.mode}, at most $${item.usd.toFixed(2)} each time`}
                on={item.enabled}
                onChange={(enabled) => void change('change-schedule', { id: item.id, enabled })}
              />
              <p className="mt-2 whitespace-pre-wrap break-words text-gray-300">{item.prompt}</p>
              <div className="mt-2 flex flex-wrap items-baseline gap-x-4 gap-y-1">
                {item.runs.length === 0 && <span className="text-gray-500">Has not run yet</span>}
                {item.runs.slice(0, 5).map((run) => (
                  <button key={run.chat} onClick={() => onOpenChat(run.chat, item.prompt.slice(0, 60))} className={QUIET}>{new Date(run.at).toLocaleString()}, {run.state}</button>
                ))}
                <button onClick={() => void change('change-schedule', { id: item.id })} className={`ml-auto ${QUIET}`}>Remove</button>
              </div>
            </div>
          ))}
        </div>
      )}
      <Group title="Add one" about="Each run calls the model and costs money. A model without a known price is held only by the time.">
        <form onSubmit={(e) => { e.preventDefault(); void add(); }} className="space-y-3">
          <textarea required rows={3} value={prompt} onChange={(e) => setPrompt(e.target.value)} aria-label="What to do" placeholder="What to do, such as: check the specification again and tell me which gaps are new" className={`block w-full resize-y ${FIELD}`} />
          <div className="flex flex-wrap items-center gap-2">
            <input required list="times" value={when} onChange={(e) => setWhen(e.target.value)} aria-label="When" className={`w-44 ${FIELD}`} />
            <datalist id="times">{['daily 07:00', 'weekdays 08:00', 'every 2h', 'every 1d', '0 9 * * 1'].map((time) => <option key={time} value={time} />)}</datalist>
            <select value={mode} onChange={(e) => setMode(e.target.value)} aria-label="What it may do" className={FIELD}>
              {(data?.modes ?? []).map((name) => <option key={name} value={name}>{MODES[name] ?? name}</option>)}
            </select>
            <label className="flex items-center gap-2 text-sm text-gray-500">at most $<input required type="number" min={0.01} max={100} step={0.01} value={usd} onChange={(e) => setUsd(e.target.value)} className={`w-24 ${FIELD}`} /></label>
            <button className={MAIN}>Add</button>
          </div>
        </form>
      </Group>
    </Page>
  );
}
