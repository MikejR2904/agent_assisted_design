'use client';

import { useMemo } from 'react';
import type { ChatView } from '@/lib/agentChat/view';

/** What this chat did so far, counted from its own record. */
export function ChatFacts({ view }: { view: ChatView }) {
  const facts = useMemo(() => {
    const steps = new Map<string, { count: number; failed: number }>();
    const count = { turns: 0, seconds: 0, calls: 0, steps: 0, failed: 0, allowed: 0, declined: 0, said: 0 };
    const files = new Set<string>();
    const names = new Map<number, string>();
    const asks = new Set<string>();
    for (const event of view.events) {
      if (event.copied) continue;
      if (event.type === 'tool_start') names.set(event.seq, event.tool);
      if (event.type === 'ask') asks.add(event.id);
      if (event.type === 'tool_end') {
        const name = names.get(event.call) ?? 'unknown';
        const known = steps.get(name) ?? { count: 0, failed: 0 };
        const failed = event.status === 'succeeded' ? 0 : 1;
        steps.set(name, { count: known.count + 1, failed: known.failed + failed });
        count.steps += 1;
        count.failed += failed;
        event.files.forEach((file) => files.add(file.path));
      }
      if (event.type === 'answered' && asks.has(event.id)) {
        if (event.choice === 'no') count.declined += 1;
        else if (event.choice !== 'stopped') count.allowed += 1;
      }
      if (event.type === 'user') count.said += 1;
      if (event.type === 'turn_end') {
        count.turns += 1;
        count.seconds += event.seconds;
        count.calls += event.steps ?? 0;
      }
    }
    return { ...count, files: files.size, tools: [...steps].sort((a, b) => b[1].count - a[1].count) };
  }, [view.events]);

  const state = view.state;
  const unpriced = state?.turns_without_price ? ` and ${state.turns_without_price} without a price` : '';
  const spent = state?.spent === undefined ? 'unknown' : `$${Number(state.spent).toFixed(4)}${unpriced}`;

  return (
    <div className="h-full overflow-y-auto text-sm">
      <Group title="This chat">
        <Fact name="Your messages" value={facts.said} />
        <Fact name="Turns of the agent" value={facts.turns} />
        <Fact name="Model calls" value={facts.calls} />
        <Fact name="Time in turns" value={`${Math.round(facts.seconds)} s`} />
        <Fact name="Cost since it was opened" value={spent} />
      </Group>
      <Group title="You decided">
        <Fact name="Allowed" value={facts.allowed} />
        <Fact name="Declined" value={facts.declined} />
      </Group>
      <Group title="Steps">
        <Fact name="All" value={facts.steps} />
        <Fact name="Not succeeded" value={facts.failed} />
        <Fact name="Files touched" value={facts.files} />
        {facts.tools.map(([name, { count, failed }]) => (
          <Fact key={name} name={name.replace(/_/g, ' ')} value={failed ? `${count}, ${failed} not` : count} quiet />
        ))}
      </Group>
      {state?.sandbox && (
        <Group title="Where commands run">
          <p className="text-gray-400">
            {state.sandbox === 'NOT SANDBOXED'
              ? 'On this computer, without a sandbox. Read a command before you allow it.'
              : state.sandbox}
          </p>
        </Group>
      )}
    </div>
  );
}

function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="px-4 py-3">
      <h3 className="mb-2 text-gray-500">{title}</h3>
      <div className="space-y-1.5">{children}</div>
    </section>
  );
}

function Fact({ name, value, quiet = false }: { name: string; value: React.ReactNode; quiet?: boolean }) {
  return (
    <p className="flex justify-between gap-3">
      <span className={quiet ? 'text-gray-500' : 'text-gray-300'}>{name}</span>
      <span className="text-right text-gray-300">{value}</span>
    </p>
  );
}
