'use client';

import { useSettings } from '@/hooks/useSettings';
import type { Counted } from '@/lib/agentChat/settings';
import { Group, Page } from './controls';

const DAYS = 14;
const whole = (value: number) => value.toLocaleString();
const share = (part: number, all: number) => (all === 0 ? 'none yet' : `${part} of ${all}`);

function time(seconds: number): string {
  if (seconds < 90) return `${Math.round(seconds)} s`;
  const minutes = seconds / 60;
  return minutes < 90 ? `${Math.round(minutes)} min` : `${(minutes / 60).toFixed(1)} h`;
}

/** Money without a known price is said, and never shown as nothing. */
function money({ usd, unpriced }: Counted): string {
  const known = `$${Number(usd).toFixed(4)}`;
  if (unpriced === 0) return known;
  return Number(usd) === 0 ? 'unknown' : `${known} and more`;
}

export function UsageSettings({ workspace }: { workspace: string }) {
  const { data, problem } = useSettings('usage', workspace);
  const total = data?.total;
  return (
    <Page title="Usage" about="What the chats of this folder took, counted from their own records." problem={problem} loading={!data}>
      {data && total && (
        <>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-5 sm:grid-cols-4">
            <Fact name="Spent" value={money(total)} about={total.turns + total.small === 0 ? 'nothing yet' : total.unpriced > 0 ? `${total.unpriced} without a known price` : 'every call has a price'} />
            <Fact name="Turns finished" value={share(total.finished, total.turns)} about={`in ${data.chats} chat${data.chats === 1 ? '' : 's'}`} />
            <Fact name="Time in turns" value={time(total.seconds)} about={`${whole(total.calls)} model call${total.calls === 1 ? '' : 's'}`} />
            <Fact name="Tokens" value={whole(total.input_tokens + total.output_tokens)} about={`${whole(total.output_tokens)} written`} />
            <Fact name="Steps that worked" value={share(total.steps - total.failed, total.steps)} about="reading, changing, running" />
            <Fact name="You allowed" value={share(total.allowed, total.allowed + total.declined)} about="of what it asked" />
            <Fact name="Small tasks" value={whole(total.small)} about="commit messages, editor" />
          </dl>
          {total.unpriced > 0 && <p className="text-sm text-gray-500">Tokens are counted only where the price is known. List the models of the service under Models, and the prices are saved where the service says them.</p>}
          {data.models.length > 0 && <Counts title="By model" first="Model" rows={data.models.map((item) => ({ ...item, label: item.name }))} />}
          {data.days.length > 0 && <Counts title="By day" first="Day" rows={data.days.slice(-DAYS).reverse().map((item) => ({ ...item, label: item.day }))} />}
          {data.chip.length > 0 && (
            <Group title="The chip flow" about="From the log of the gates.">
              <dl className="space-y-1.5 text-sm">
                {data.chip.map((item) => (
                  <div key={item.of} className="flex justify-between gap-4" title={item.of}>
                    <dt className="text-gray-300">{item.name}</dt>
                    <dd className="text-gray-300">{item.value === null ? 'not measured' : item.of.endsWith('rate') ? `${Math.round(item.value * 100)}%` : whole(item.value)}</dd>
                  </div>
                ))}
              </dl>
            </Group>
          )}
        </>
      )}
    </Page>
  );
}

function Fact({ name, value, about }: { name: string; value: string; about: string }) {
  return (
    <div>
      <dt className="text-xs text-gray-500">{name}</dt>
      <dd className="text-lg text-gray-100">{value}</dd>
      <dd className="text-xs text-gray-500">{about}</dd>
    </div>
  );
}

function Counts({ title, first, rows }: { title: string; first: string; rows: Array<Counted & { label: string }> }) {
  return (
    <Group title={title}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-gray-500">
            <tr>{[first, 'Turns', 'Finished', 'Small tasks', 'Time', 'Spent'].map((name, index) => <th key={name} className={`pb-1.5 font-normal ${index ? 'pl-4 text-right' : ''}`}>{name}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.label} className="border-t border-surface-overlay text-gray-300">
                <td className="break-all py-1.5">{row.label}</td>
                {[whole(row.turns), whole(row.finished), whole(row.small), time(row.seconds), money(row)].map((value, index) => <td key={index} className="whitespace-nowrap py-1.5 pl-4 text-right">{value}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Group>
  );
}
