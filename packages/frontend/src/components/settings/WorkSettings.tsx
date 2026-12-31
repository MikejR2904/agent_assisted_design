'use client';

import { useSettings } from '@/hooks/useSettings';
import { Group, NumberField, Page, QUIET, Row, Switch } from './controls';

const SWITCHES: Array<{ key: string; label: string; about?: string }> = [
  { key: 'web', label: 'Read pages from the web', about: 'It asks before it opens an address.' },
  { key: 'show_reasoning', label: 'Show the thinking of the model', about: 'Only while it works. It is never kept.' },
  { key: 'format_on_edit', label: 'Format a file after a change' },
  { key: 'diagnostics_on_edit', label: 'Check a file for errors after a change' },
  { key: 'autocompact', label: 'Summarise a long chat when it gets too long for the model' },
  { key: 'turn_notes', label: 'Keep a short note about each turn', about: 'One more call to the small model for each turn. It helps later chats to find what was done and why.' },
];

/** How far the agent of a chat may go before it asks or stops. */
export function WorkSettings({ workspace }: { workspace: string }) {
  const { data, problem, change } = useSettings('work', workspace);
  const save = (key: string, value: unknown) => void change('work', { values: { [key]: value } });
  const number = (key: string) => {
    const value = data?.work[key];
    return typeof value === 'number' ? value : null;
  };
  return (
    <Page title="Permissions" about="How far the agent goes before it asks or stops. Whether it asks at all is set in each chat, under the message." problem={problem || data?.problem} loading={!data}>
      {data && (
        <>
          <Group title="Limits">
            <Row label="Most steps in one turn"><NumberField label="Most steps in one turn" value={number('max_steps')} min={1} onSave={(value) => save('max_steps', value)} /></Row>
            <Row label="Most money for one chat, in dollars" about="Counted from when the chat was opened, by what the service charged or else by the price list. A turn that reaches it stops.">
              <NumberField label="Most money for one chat" value={number('max_budget_usd')} min={0.01} step={0.01} empty="no limit" onSave={(value) => save('max_budget_usd', value)} />
            </Row>
          </Group>
          <Group title="While it works">
            {SWITCHES.map(({ key, label, about }) => (
              <Switch key={key} label={label} about={about} on={data.work[key] === true} onChange={(on) => save(key, on)} />
            ))}
          </Group>
          <Group title="Always allowed in this folder" about="What you answered with “always”. Take one back and it asks again.">
            {data.approved.length === 0 && <p className="text-sm text-gray-500">Nothing.</p>}
            {data.approved.map((item) => (
              <Row key={`${item.tool} ${item.match}`} label={item.match} about={item.tool.replace(/_/g, ' ')}>
                <button onClick={() => void change('withdraw', item)} className={QUIET}>Take back</button>
              </Row>
            ))}
          </Group>
          {data.rules.length > 0 && (
            <Group title="Your rules" about="From the settings file. The last rule that fits counts.">
              {data.rules.map((rule, index) => (
                <p key={index} className="text-sm text-gray-300">
                  {rule.action}: <code className="font-mono text-xs">{rule.pattern}</code> <span className="text-gray-500">{rule.tool}</span>
                </p>
              ))}
            </Group>
          )}
        </>
      )}
    </Page>
  );
}
