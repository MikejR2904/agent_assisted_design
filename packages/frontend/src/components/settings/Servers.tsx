'use client';

import { useState } from 'react';
import { settingsApi, type Server } from '@/lib/agentChat/settings';
import type { ExtensionPart } from './ExtensionSettings';
import { CARD, FIELD, FORM, Group, MAIN, PLAIN, QUIET, Row } from './controls';
import { useTry } from './tried';

export function Servers({ workspace, data, change }: ExtensionPart) {
  const [adding, setAdding] = useState(false);
  return (
    <>
      <p className="text-sm text-gray-500">An MCP server is a program that gives the agent more tools. It starts with each chat, and the agent asks before it uses one of its tools.</p>
      {adding
        ? <ServerForm onSave={async (given) => { if (await change('add-server', given)) setAdding(false); }} onCancel={() => setAdding(false)} />
        : <button onClick={() => setAdding(true)} className={MAIN}>Add a server</button>}
      {data.servers.length > 0 && (
        <Group title="Your servers">
          {data.servers.map((server) => <ServerCard key={server.name} server={server} workspace={workspace} change={change} chip={data.chip} />)}
        </Group>
      )}
    </>
  );
}

function ServerForm({ onSave, onCancel }: { onSave: (given: object) => Promise<void>; onCancel: () => void }) {
  const [name, setName] = useState('');
  const [line, setLine] = useState('');
  return (
    <form onSubmit={(e) => { e.preventDefault(); void onSave({ name, line }); }} className={`space-y-3 ${FORM}`}>
      <input required autoFocus value={name} onChange={(e) => setName(e.target.value)} aria-label="Name" placeholder="Short name, such as waves" className={`w-full ${FIELD}`} />
      <input required value={line} onChange={(e) => setLine(e.target.value)} aria-label="Command or address" placeholder="Command, or an address such as http://localhost:9000/mcp" className={`w-full font-mono text-xs ${FIELD}`} />
      <p className="text-gray-500">It stays off until you looked at its tools. Do not write a key here; put it into the settings file as a variable of the server.</p>
      <div className="flex items-center gap-4"><button className={MAIN}>Add</button><button type="button" onClick={onCancel} className={QUIET}>Cancel</button></div>
    </form>
  );
}

function ServerCard({ server, workspace, change, chip }: { server: Server; workspace: string; change: ExtensionPart['change']; chip: boolean }) {
  const [writes, setWrites] = useState((server.writes ?? []).join(', '));
  const { working, answer: tools, problem, ask } = useTry<Array<{ name: string; description: string }>>();
  const allowed = (name: string) => server.allow_tools.length === 0 || server.allow_tools.includes(name);
  const allow = (name: string, on: boolean) => {
    const names = (tools ?? []).map((tool) => tool.name).filter((one) => (one === name ? on : allowed(one)));
    if (names.length > 0) void change('change-server', { name: server.name, allow_tools: names.length === tools?.length ? [] : names });
  };
  const saveWrites = () => {
    const folders = writes.split(',').map((one) => one.trim()).filter(Boolean);
    if (folders.join() !== (server.writes ?? []).join()) void change('change-server', { name: server.name, writes: folders.length ? folders : null });
  };
  return (
    <div className={`space-y-2 ${CARD}`}>
      <div className="flex flex-wrap items-baseline gap-x-3">
        <span className="text-gray-100">{server.name}</span>
        <span className={`ml-auto ${server.on ? 'text-success' : 'text-gray-500'}`}>{server.on ? 'On' : 'Off'}</span>
      </div>
      <code className="block break-all font-mono text-xs text-gray-300">{server.line}</code>
      {server.variables.length > 0 && <p className="text-gray-500">With {server.variables.join(', ')}</p>}
      {server.allow_tools.length > 0 && !tools && <p className="text-gray-500">Only {server.allow_tools.join(', ')}</p>}
      {chip && (
        <Row label="Folders it writes to" about="A change in another folder of the chip flow is put back.">
          <input aria-label="Folders it writes to" value={writes} placeholder="none" onChange={(e) => setWrites(e.target.value)} onBlur={saveWrites} onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur(); }} className={`w-48 ${FIELD}`} />
        </Row>
      )}
      {tools?.map((tool) => (
        <label key={tool.name} className="flex items-start gap-2 text-gray-400">
          <input type="checkbox" checked={allowed(tool.name)} onChange={(e) => allow(tool.name, e.target.checked)} className="mt-1" />
          <span className="min-w-0"><span className="text-gray-200">{tool.name}</span> <span className="line-clamp-2">{tool.description}</span></span>
        </label>
      ))}
      {tools?.length === 0 && <p className="text-gray-500">It answered, and has no tools.</p>}
      {problem && <p role="alert" className="break-words text-error">{problem}</p>}
      <div className="flex flex-wrap items-center gap-4">
        <button onClick={() => void change('change-server', { name: server.name, on: !server.on })} className={server.on || !tools ? PLAIN : MAIN}>{server.on ? 'Switch off' : 'Switch on'}</button>
        <button disabled={working} onClick={() => void ask(() => settingsApi.tryServer(workspace, server.name))} className={QUIET}>{working ? 'Starting it' : 'Start it and list its tools'}</button>
        <button onClick={() => void change('remove-server', { name: server.name })} className={QUIET}>Remove</button>
      </div>
    </div>
  );
}
