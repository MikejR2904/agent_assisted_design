'use client';

import { useEffect, useState } from 'react';
import type { AgentConfig } from '@agent_design/shared/types';
import { useSettings } from '@/hooks/useSettings';
import type { Helper, HelperPlace, Service } from '@/lib/agentChat/settings';
import { useAgentStore } from '@/lib/stores/agentStore';
import { CARD, FIELD, Group, MAIN, Page, QUIET, Row } from './controls';
import { ModelChoice } from './ModelChoice';

const MAY: Record<NonNullable<Helper['tools']>, string> = {
  'read-only': 'reads only',
  edit: 'reads and changes files',
  all: 'reads, changes files and runs commands',
};
const GROUPS: Array<{ places: HelperPlace[]; title: string; about: string }> = [
  { places: ['here'], title: 'In this folder', about: 'They come before the ones for every folder.' },
  { places: ['everywhere'], title: 'In every folder', about: 'Write an agent once and use it in every project.' },
  { places: ['claude here', 'claude everywhere', 'settings'], title: 'From elsewhere', about: 'Agents of Claude Code and of the settings file. They are used as they are; copy one to change it.' },
];

interface Draft {
  name: string;
  description: string;
  instructions: string;
  tools: NonNullable<Helper['tools']>;
  model: string;
  steps: number | null;
  place: 'everywhere' | 'here';
  /** False when the form changes a helper that is there. */
  new: boolean;
}

const EMPTY: Draft = { name: '', description: '', instructions: '', tools: 'read-only', model: '', steps: null, place: 'everywhere', new: true };

const draftOf = (helper: Helper, change: Partial<Draft>): Draft => ({
  ...EMPTY,
  name: helper.name,
  description: helper.description ?? '',
  instructions: helper.instructions ?? '',
  tools: helper.tools ?? 'read-only',
  model: helper.model ?? '',
  steps: helper.steps ?? null,
  ...change,
});

function fromClassic(agent: AgentConfig): Draft {
  const runs = agent.assignedTools.some((tool) => tool.startsWith('run_'));
  const role = agent.roleDescription.trim();
  return {
    ...EMPTY,
    name: agent.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^[^a-z]+|-+$/g, '').slice(0, 40),
    description: role.split(/(?<=[.!?])\s/)[0].slice(0, 200),
    instructions: role,
    tools: runs ? 'all' : agent.assignedTools.includes('write_rtl') ? 'edit' : 'read-only',
  };
}

/** The agents a chat can hand work to: make them, change them, and use them in other folders. */
export function HelperSettings({ workspace }: { workspace: string }) {
  const { data, problem, change } = useSettings('agents', workspace);
  const models = useSettings('models', workspace);
  const [draft, setDraft] = useState<Draft | null>(null);
  const { agents, fetchAgents } = useAgentStore();
  useEffect(() => { void fetchAgents(); }, [fetchAgents]);

  return (
    <Page
      title="Agents"
      about="Nailong hands work to these when their description fits. Each one can have its own model and may do only what you allow."
      problem={problem}
      loading={!data}
    >
      {draft ? (
        <HelperForm
          draft={draft}
          services={models.data?.services ?? []}
          onSave={async (given) => { if (await change('agent', given)) setDraft(null); }}
          onCancel={() => setDraft(null)}
        />
      ) : (
        <button onClick={() => setDraft(EMPTY)} className={MAIN}>New agent</button>
      )}
      {!draft && GROUPS.map(({ places, title, about }) => {
        const shown = data?.helpers.filter((helper) => places.includes(helper.place)) ?? [];
        if (shown.length === 0) return null;
        return (
          <Group key={title} title={title} about={about}>
            {shown.map((helper) => {
              const { place } = helper;
              const own = place === 'here' || place === 'everywhere' ? place : null;
              const other = place === 'everywhere' ? 'here' : 'everywhere';
              return (
                <div key={`${place}-${helper.file}-${helper.name}`} className={CARD}>
                  <div className="flex flex-wrap items-baseline gap-x-3">
                    <span className="text-gray-100">{helper.name}</span>
                    {helper.tools && <span className="text-gray-500">{MAY[helper.tools]}{helper.model && `, with ${helper.model}`}</span>}
                    {!helper.counts && !helper.problem && <span className="ml-auto text-warning">Not used here: another one has this name</span>}
                  </div>
                  {helper.description && <p className="mt-1 text-gray-400">{helper.description}</p>}
                  {helper.problem && <p className="mt-1 break-words text-error">{helper.problem}</p>}
                  <div className="mt-2 flex flex-wrap items-center gap-4">
                    {own && !helper.problem && <button onClick={() => setDraft(draftOf(helper, { place: own, new: false }))} className={QUIET}>Change</button>}
                    {!helper.problem && (
                      <button onClick={() => setDraft(draftOf(helper, { place: other }))} className={QUIET}>
                        {other === 'here' ? 'Copy to this folder' : 'Copy to every folder'}
                      </button>
                    )}
                    {own && <button onClick={() => { if (window.confirm(`Delete the agent ${helper.name}? Its file is removed.`)) void change('remove-agent', { place: own, name: helper.name }); }} className={`ml-auto ${QUIET}`}>Delete</button>}
                  </div>
                </div>
              );
            })}
          </Group>
        );
      })}
      {!draft && agents.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-gray-500 hover:text-gray-100">Agents of the classic chat ({agents.length})</summary>
          <div className="mt-3 space-y-2">
            {agents.map((agent) => (
              <Row key={agent.id} label={agent.name} about={agent.roleDescription.slice(0, 120)}>
                <button onClick={() => setDraft(fromClassic(agent))} className={QUIET}>Use it in the chat too</button>
              </Row>
            ))}
          </div>
        </details>
      )}
    </Page>
  );
}

function HelperForm({ draft, services, onSave, onCancel }: {
  draft: Draft;
  services: Service[];
  onSave: (draft: Draft) => Promise<void>;
  onCancel: () => void;
}) {
  const [given, setGiven] = useState(draft);
  const [working, setWorking] = useState(false);
  const set = (change: Partial<Draft>) => setGiven((before) => ({ ...before, ...change }));
  const submit = async () => { setWorking(true); await onSave(given); setWorking(false); };
  return (
    <form onSubmit={(e) => { e.preventDefault(); void submit(); }} className="space-y-4 text-sm">
      <label className="block text-gray-300">Name
        <input required autoFocus={given.new} disabled={!given.new} value={given.name} onChange={(e) => set({ name: e.target.value })} placeholder="timing-reviewer" className={`mt-1 block w-full disabled:opacity-60 ${FIELD}`} />
      </label>
      <label className="block text-gray-300">When to use it
        <input required value={given.description} onChange={(e) => set({ description: e.target.value })} placeholder="Checks a module for paths that are too long" className={`mt-1 block w-full ${FIELD}`} />
      </label>
      <label className="block text-gray-300">What it should do
        <textarea required rows={8} value={given.instructions} onChange={(e) => set({ instructions: e.target.value })} className={`mt-1 block w-full ${FIELD}`} />
      </label>
      <Row label="What it may do" about="The rules for asking you are the same as in the chat.">
        <select aria-label="What it may do" value={given.tools} onChange={(e) => set({ tools: e.target.value as Draft['tools'] })} className={FIELD}>
          {Object.entries(MAY).map(([level, text]) => <option key={level} value={level}>{text}</option>)}
        </select>
      </Row>
      <Row label="Model">
        <ModelChoice label="Model" value={given.model} services={services} offers={{}} none="As the chat" onChoose={(model) => set({ model })} />
      </Row>
      <Row label="Most steps" about="Empty: as many as the settings allow">
        <input type="number" aria-label="Most steps" min={1} max={200} value={given.steps ?? ''} onChange={(e) => set({ steps: e.target.value ? Number(e.target.value) : null })} className={`w-28 ${FIELD}`} />
      </Row>
      <Row label="Where it is kept">
        <select aria-label="Where it is kept" disabled={!given.new} value={given.place} onChange={(e) => set({ place: e.target.value as Draft['place'] })} className={`disabled:opacity-60 ${FIELD}`}>
          <option value="everywhere">for every folder</option>
          <option value="here">in this folder only</option>
        </select>
      </Row>
      <button disabled={working} className={MAIN}>Save</button>
      <button type="button" onClick={onCancel} className={`ml-3 ${QUIET}`}>Cancel</button>
    </form>
  );
}
