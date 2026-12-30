'use client';

import { useState } from 'react';
import { useSettings } from '@/hooks/useSettings';
import type { Memory } from '@/lib/agentChat/settings';
import { CARD, Decide, FIELD, Group, MAIN, Page, QUIET, Row } from './controls';

/** What the agent carries from chat to chat, and what a person can do about it. */
export function MemorySettings({ workspace }: { workspace: string }) {
  const { data, problem, change } = useSettings('memory', workspace);
  const [text, setText] = useState('');
  const [scope, setScope] = useState('project');
  const add = async () => { if (await change('pin', { text, scope })) setText(''); };
  const open = data?.findings.filter((item) => item.status === 'proposed') ?? [];
  const settled = data?.findings.filter((item) => item.status !== 'proposed') ?? [];
  return (
    <Page title="Memory" about="What Nailong carries from chat to chat in this folder." problem={problem} loading={!data}>
      {data && (
        <>
          <Group title="Rules it always gets" about="Short rules that are in every request.">
            <form onSubmit={(e) => { e.preventDefault(); void add(); }} className="flex flex-wrap gap-2">
              <input required value={text} onChange={(e) => setText(e.target.value)} aria-label="New rule" placeholder="Reset is active low in every module" className={`min-w-[14rem] flex-1 ${FIELD}`} />
              <select aria-label="Where the rule counts" value={scope} onChange={(e) => setScope(e.target.value)} className={FIELD}>
                <option value="project">this folder</option>
                <option value="user">every folder</option>
              </select>
              <button className={MAIN}>Add</button>
            </form>
            {data.pins.map((pin) => (
              <Row key={pin.id} label={pin.text} about={pin.scope === 'user' ? 'every folder' : 'this folder'}>
                <button onClick={() => void change('unpin', { id: pin.id })} className={QUIET}>Remove</button>
              </Row>
            ))}
          </Group>
          {open.length > 0 && (
            <Group title="Findings that wait for you" about="An agent found these out. Other agents take them as true once you accept them.">
              {open.map((item) => (
                <div key={item.id} className={`space-y-2 ${CARD}`}>
                  <p className="text-gray-200">{item.claim}</p>
                  <p className="text-gray-500">
                    {item.topic}{item.stale && ', and the files it is about have changed since'}
                    {item.conflicts_with.length > 0 && `. Accepting it replaces ${item.conflicts_with.join(', ')}`}
                  </p>
                  <Decide onDecide={(accept, why) => change('finding', { id: item.id, accept, why })} />
                </div>
              ))}
            </Group>
          )}
          <Kept memory={data} settled={settled} />
        </>
      )}
    </Page>
  );
}

function Kept({ memory, settled }: { memory: Memory; settled: Memory['findings'] }) {
  const parts: Array<{ title: string; none: string; items: React.ReactNode[] }> = [
    { title: 'Instruction files', none: 'No AGENTS.md or CLAUDE.md is read here.', items: memory.files.map((file) => <span key={file.path} className="break-all">{file.path} <span className="text-gray-500">{file.characters} characters</span></span>) },
    { title: 'Findings you decided on', none: 'None yet.', items: settled.map((item) => <span key={item.id}>{item.claim} <span className="text-gray-500">{item.status}{item.withdrawn_because && `: ${item.withdrawn_because}`}</span></span>) },
    { title: 'Notes of the agent', none: 'None yet.', items: memory.notes.map((note) => <details key={note.title}><summary className="cursor-pointer">{note.title}</summary><pre className="mt-1 whitespace-pre-wrap font-sans text-gray-500">{note.text}</pre></details>) },
    { title: 'Wiki pages', none: 'None yet.', items: memory.wiki.map((page) => <span key={page.name}>{page.name}{page.stale && <span className="text-warning"> out of date</span>}</span>) },
    { title: 'Documents it can look things up in', none: 'None added.', items: memory.sources.map((line) => <span key={line}>{line}</span>) },
  ];
  return (
    <Group title="Also kept">
      {parts.map(({ title, none, items }) => (
        <details key={title} className="text-sm">
          <summary className="cursor-pointer text-gray-300">{title} <span className="text-gray-500">{items.length}</span></summary>
          <ul className="mt-2 space-y-1.5 pl-4 text-gray-300">
            {items.length === 0 ? <li className="text-gray-500">{none}</li> : items.map((item, index) => <li key={index}>{item}</li>)}
          </ul>
        </details>
      ))}
    </Group>
  );
}
