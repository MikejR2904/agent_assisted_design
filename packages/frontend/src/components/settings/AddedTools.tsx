'use client';

import { useState } from 'react';
import { settingsApi, type AddedTool, type Place, type Tried } from '@/lib/agentChat/settings';
import type { ExtensionPart } from './ExtensionSettings';
import { CARD, FIELD, FORM, Group, MAIN, PLAIN, QUIET } from './controls';
import { Outcome, readArguments, useTry } from './tried';

const START = `from nailong_agent_sdk.starter import tool

# The folders of the project this tool writes to. Leave it empty when it only reads.
WRITES = []


@tool
def count_lines(path: str) -> int:
    """Count the lines of a file of the project."""
    return len((PROJECT / path).read_text().splitlines())
`;
const DRAFT = 'Write a tool for yourself with propose_tool. The tool should ';
const STATE: Record<AddedTool['state'], { text: string; tone: string }> = {
  on: { text: 'On', tone: 'text-success' },
  off: { text: 'Off', tone: 'text-gray-500' },
  new: { text: 'Waits for you to read it', tone: 'text-warning' },
  changed: { text: 'Changed since you switched it on, so it is off', tone: 'text-warning' },
};

interface Draft { name: string; place: Place; code: string; digest: string | null }

export function AddedTools({ workspace, data, change, onAsk }: ExtensionPart & { onAsk: (text: string) => void }) {
  const [draft, setDraft] = useState<Draft | null>(null);
  return (
    <>
      <p className="text-sm text-gray-500">
        A tool is a Python function the agent can call. It is code and runs on this computer with your rights, so read it before you switch it on. The agent asks before each use, unless the code marks the tool as read only.
      </p>
      {draft ? (
        <ToolForm draft={draft} onSave={async (given) => { if (await change('save-tool', given)) setDraft(null); }} onCancel={() => setDraft(null)} />
      ) : (
        <div className="flex flex-wrap gap-3">
          <button onClick={() => setDraft({ name: '', place: 'here', code: START, digest: null })} className={MAIN}>New tool</button>
          <button onClick={() => onAsk(DRAFT)} className={PLAIN}>Let the agent write one</button>
        </div>
      )}
      {!draft && data.tools.length > 0 && (
        <Group title="Your tools">
          {data.tools.map((item) => (
            <ToolCard
              key={`${item.place} ${item.name} ${item.digest}`}
              item={item}
              workspace={workspace}
              change={change}
              onChange={() => setDraft({ name: item.name, place: item.place, code: item.code, digest: item.digest })}
            />
          ))}
        </Group>
      )}
    </>
  );
}

function ToolCard({ item, workspace, change, onChange }: { item: AddedTool; workspace: string; change: ExtensionPart['change']; onChange: () => void }) {
  const [open, setOpen] = useState(item.state === 'new' || item.state === 'changed');
  const [sure, setSure] = useState(false);
  const [working, setWorking] = useState(false);
  const about = { place: item.place, name: item.name, digest: item.digest };
  const flip = async (on: boolean) => { setWorking(true); await change('switch-tool', { ...about, on }); setWorking(false); };
  const { text, tone } = STATE[item.state];
  return (
    <div className={`space-y-2 ${CARD}`}>
      <div className="flex flex-wrap items-baseline gap-x-3">
        <span className="text-gray-100">{item.name}</span>
        <span className="text-gray-500">{item.place === 'here' ? 'in this folder' : 'in every folder'}</span>
        <span className={`ml-auto ${tone}`}>{text}</span>
      </div>
      {item.tools.map((tool) => (
        <p key={tool.name} className="text-gray-400">
          <code className="font-mono text-xs text-gray-300">{tool.name}({tool.arguments.map((one) => one.name).join(', ')})</code> {tool.about}
        </p>
      ))}
      {item.problem
        ? <p className="break-words text-error">{item.problem}</p>
        : <p className="text-gray-500">{item.writes === null ? 'It does not say where it writes.' : item.writes.length ? `It writes to ${item.writes.join(', ')}.` : 'It says it only reads.'}</p>}
      {open && <pre className="max-h-96 overflow-auto rounded-lg bg-surface-raised p-3 font-mono text-xs text-gray-300">{item.code}</pre>}
      {open && !item.problem && <TryTool item={item} workspace={workspace} />}
      <div className="flex flex-wrap items-center gap-4">
        {item.state === 'on'
          ? <button disabled={working} onClick={() => void flip(false)} className={PLAIN}>Switch off</button>
          : open && !item.problem && <button disabled={working} onClick={() => void flip(true)} className={MAIN}>{working ? 'Looking' : 'I read it, switch it on'}</button>}
        <button onClick={() => setOpen(!open)} className={QUIET}>{open ? 'Hide the code' : 'Read and try'}</button>
        <button onClick={onChange} className={QUIET}>Change</button>
        <button onClick={() => { if (sure) void change('remove-tool', about); else setSure(true); }} onBlur={() => setSure(false)} className={QUIET}>{sure ? 'Really delete the file?' : 'Delete'}</button>
      </div>
    </div>
  );
}

const EXAMPLES: Record<string, unknown> = { int: 1, float: 1, bool: true };

function TryTool({ item, workspace }: { item: AddedTool; workspace: string }) {
  const [name, setName] = useState(item.tools[0]?.name ?? '');
  const example = (tool: string) => JSON.stringify(Object.fromEntries((item.tools.find((one) => one.name === tool)?.arguments ?? []).map((one) => [one.name, EXAMPLES[one.type] ?? ''])));
  const [text, setText] = useState(example(name));
  const { working, answer, problem, ask } = useTry<{ status: string; output: string; files: Tried }>();
  const run = () => void ask(async () => settingsApi.tryTool(workspace, { place: item.place, name: item.name, digest: item.digest, tool: name, arguments: readArguments(text) }));
  return (
    <div className="space-y-2">
      <form onSubmit={(e) => { e.preventDefault(); run(); }} className="flex flex-wrap items-center gap-2">
        {item.tools.length > 1 && (
          <select aria-label="Tool" value={name} onChange={(e) => { setName(e.target.value); setText(example(e.target.value)); }} className={FIELD}>
            {item.tools.map((tool) => <option key={tool.name}>{tool.name}</option>)}
          </select>
        )}
        <input aria-label="Arguments" value={text} onChange={(e) => setText(e.target.value)} className={`min-w-[12rem] flex-1 font-mono text-xs ${FIELD}`} />
        <button disabled={working} className={PLAIN}>{working ? 'Running' : 'Try it once'}</button>
      </form>
      <p className="text-gray-500">It runs in a copy of the folder, without your keys. Code that names a full path still reaches the real file.</p>
      {answer && <Outcome title={answer.status === 'succeeded' ? 'It answered:' : 'It failed:'} good={answer.status === 'succeeded'} output={answer.output} files={answer.files} />}
      {problem && <Outcome title="It could not be tried" good={false} output="" problem={problem} />}
    </div>
  );
}

function ToolForm({ draft, onSave, onCancel }: { draft: Draft; onSave: (given: Draft) => Promise<void>; onCancel: () => void }) {
  const [given, setGiven] = useState(draft);
  const fresh = draft.digest === null;
  return (
    <form onSubmit={(e) => { e.preventDefault(); void onSave(given); }} className={`space-y-3 ${FORM}`}>
      <div className="flex flex-wrap gap-3">
        <input required autoFocus={fresh} disabled={!fresh} value={given.name} onChange={(e) => setGiven({ ...given, name: e.target.value })} aria-label="Name of the file" placeholder="Name, such as count_lines" className={`min-w-[12rem] flex-1 ${FIELD}`} />
        <select disabled={!fresh} aria-label="Where" value={given.place} onChange={(e) => setGiven({ ...given, place: e.target.value as Place })} className={FIELD}>
          <option value="here">In this folder</option>
          <option value="everywhere">In every folder</option>
        </select>
      </div>
      <textarea required spellCheck={false} value={given.code} onChange={(e) => setGiven({ ...given, code: e.target.value })} aria-label="Code" rows={16} className={`w-full font-mono text-xs ${FIELD}`} />
      <p className="text-gray-500">Saving does not run it. It stays off until you switch it on.</p>
      <div className="flex items-center gap-4"><button className={MAIN}>Save</button><button type="button" onClick={onCancel} className={QUIET}>Cancel</button></div>
    </form>
  );
}
