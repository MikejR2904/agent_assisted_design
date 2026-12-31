'use client';

import { useState } from 'react';
import { Tabs } from '@/components/shell/Shell';
import { useSettings, type Part } from '@/hooks/useSettings';
import type { Extensions } from '@/lib/agentChat/settings';
import { AddedTools } from './AddedTools';
import { FIELD, FORM, Group, MAIN, Page, PLAIN, QUIET, Row, Switch } from './controls';
import { Hooks } from './Hooks';
import { Servers } from './Servers';
import type { SettingsSection } from './SettingsPage';

type Kind = 'nailong' | 'tools' | 'hooks' | 'servers' | 'skills';
const KINDS: Array<{ name: Kind; label: string }> = [
  { name: 'nailong', label: 'From Nailong' },
  { name: 'tools', label: 'Tools' },
  { name: 'hooks', label: 'Hooks' },
  { name: 'servers', label: 'MCP servers' },
  { name: 'skills', label: 'Skills' },
];

export interface ExtensionPart {
  workspace: string;
  data: Extensions;
  change: Part<Extensions>['change'];
}

/** What comes with Nailong and what a person adds to it, to read, try and switch. */
export function ExtensionSettings({ workspace, onAsk, onSection }: {
  workspace: string;
  onAsk: (text: string) => void;
  onSection: (section: SettingsSection) => void;
}) {
  const { data, problem, change } = useSettings('extensions', workspace);
  const [kind, setKind] = useState<Kind>('nailong');
  const part = data && { workspace, data, change };
  return (
    <Page
      title="Extensions"
      about="What Nailong can do, and what you add to it. The signed record keeps which version was on in every chat."
      problem={problem || data?.problem}
      loading={!data}
    >
      <div className="overflow-x-auto"><Tabs<Kind> tabs={KINDS} shown={kind} onShow={setKind} wide /></div>
      {part && kind === 'nailong' && <FromNailong {...part} onSection={onSection} onKind={setKind} />}
      {part && kind === 'tools' && <AddedTools {...part} onAsk={onAsk} />}
      {part && kind === 'hooks' && <Hooks {...part} />}
      {part && kind === 'servers' && <Servers {...part} />}
      {part && kind === 'skills' && <Skills {...part} />}
    </Page>
  );
}

const WORK: Array<{ key: string; label: string; about: string }> = [
  { key: 'web', label: 'Web pages', about: 'Read a page from the web. It asks before it opens an address.' },
  { key: 'web_search', label: 'Web search', about: 'Look for pages with a search service.' },
  { key: 'turn_notes', label: 'Notes about each turn', about: 'Later chats find what was done and why. One more call to the small model for each turn.' },
  { key: 'format_on_edit', label: 'Format after a change', about: 'Runs the formatter of the project on a file the agent changed.' },
  { key: 'diagnostics_on_edit', label: 'Check after a change', about: 'Looks for errors in a file the agent changed and tells it.' },
];
const PACKS: Record<string, { label: string; about: string }> = {
  'ic-design': { label: 'Pages about chip design', about: 'A wiki about the steps of a chip, from papers and books, which the agent looks things up in.' },
};

function FromNailong({ data, change, onSection, onKind }: ExtensionPart & {
  onSection: (section: SettingsSection) => void;
  onKind: (kind: Kind) => void;
}) {
  const [adding, setAdding] = useState(false);
  const addPack = async (name: string) => { setAdding(true); await change('add-pack', { name }); setAdding(false); };
  const browser = data.servers.find((server) => server.name === 'browser');
  return (
    <>
      <Group title="Always on" about="These keep the work honest, so there is no switch for them.">
        {data.chip && <Fixed label="Gates of the chip flow" about="Each step waits for the one before it. They also hold for the tools and servers you add." />}
        <Fixed label="Signed record" about="Every turn, call, answer and file, to check and to download under Evidence." />
        <Fixed label="Undo and forks" about="Go back to any message, or try another way in a copy." />
        <Row label="Learning from errors" about="Proposes lessons from repaired errors. Each one waits for your yes.">
          <button onClick={() => onSection('learning')} className={QUIET}>Open Learning</button>
        </Row>
      </Group>
      <Group title="Yours to switch">
        {WORK.filter(({ key }) => typeof data.work[key] === 'boolean').map(({ key, label, about }) => (
          <Switch key={key} label={label} about={about} on={data.work[key] === true} onChange={(on) => void change('work', { values: { [key]: on } })} />
        ))}
        {data.packs.map((pack) => {
          const { label, about } = PACKS[pack.name] ?? { label: pack.name, about: 'Pages for the wiki of this folder.' };
          return (
            <Row key={pack.name} label={label} about={about}>
              {pack.there >= pack.pages
                ? <span className="text-sm text-gray-500">{pack.pages} pages in this folder</span>
                : <button disabled={adding} onClick={() => void addPack(pack.name)} className={PLAIN}>{adding ? 'Adding' : `Add ${pack.pages - pack.there} pages`}</button>}
            </Row>
          );
        })}
        <Row label="A browser for the agent" about="Opens pages and clicks, such as to look at a report. It needs Node, and downloads a package from npm when it first runs.">
          {browser
            ? <button onClick={() => onKind('servers')} className={QUIET}>{browser.on ? 'On' : 'Added, still off'}: open MCP servers</button>
            : <button onClick={async () => { if (await change('add-server', { name: 'browser', line: '' })) onKind('servers'); }} className={PLAIN}>Add</button>}
        </Row>
      </Group>
    </>
  );
}

function Fixed({ label, about }: { label: string; about: string }) {
  return <Row label={label} about={about}><span className="text-sm text-gray-500">On</span></Row>;
}

const FROM: Record<string, string> = { 'built-in': 'From Nailong', 'chip flow': 'For the chip flow', project: 'In this folder', user: 'In every folder' };

function Skills({ data, change }: ExtensionPart) {
  const [adding, setAdding] = useState(false);
  const places = [...new Set(data.skills.map((skill) => skill.from))];
  return (
    <>
      <p className="text-sm text-gray-500">A skill is a written way to do something. The agent reads it when it fits, or when you type / and its name.</p>
      {adding
        ? <SkillForm onSave={async (given) => { if (await change('add-skill', given)) setAdding(false); }} onCancel={() => setAdding(false)} />
        : <button onClick={() => setAdding(true)} className={MAIN}>New skill</button>}
      {places.map((place) => (
        <Group key={place} title={FROM[place] ?? `From elsewhere: ${place}`}>
          {data.skills.filter((skill) => skill.from === place).map((skill) => (
            <Switch
              key={skill.name}
              label={skill.name}
              about={`${skill.status === 'draft' ? 'Draft: it runs only when you type its name. ' : ''}${skill.about}`}
              on={skill.on}
              onChange={(on) => void change('switch-skill', { name: skill.name, on })}
            />
          ))}
        </Group>
      ))}
    </>
  );
}

function SkillForm({ onSave, onCancel }: { onSave: (given: object) => Promise<void>; onCancel: () => void }) {
  const [name, setName] = useState('');
  const [about, setAbout] = useState('');
  const [text, setText] = useState('');
  return (
    <form onSubmit={(e) => { e.preventDefault(); void onSave({ name, about, text }); }} className={`space-y-3 ${FORM}`}>
      <input required autoFocus value={name} onChange={(e) => setName(e.target.value)} aria-label="Name" placeholder="Name, such as review-timing" className={`w-full ${FIELD}`} />
      <input required value={about} onChange={(e) => setAbout(e.target.value)} aria-label="When to use it" placeholder="What it does and when to use it" className={`w-full ${FIELD}`} />
      <textarea required value={text} onChange={(e) => setText(e.target.value)} aria-label="Steps" placeholder="The steps" rows={8} className={`w-full ${FIELD}`} />
      <div className="flex items-center gap-4"><button className={MAIN}>Save</button><button type="button" onClick={onCancel} className={QUIET}>Cancel</button></div>
    </form>
  );
}
