'use client';

import { useState } from 'react';
import { settingsApi, type Hook, type Tried } from '@/lib/agentChat/settings';
import type { ExtensionPart } from './ExtensionSettings';
import { CARD, FIELD, FORM, Group, MAIN, PLAIN, QUIET, Row } from './controls';
import { Outcome, readArguments, useTry } from './tried';

const WHEN: Record<string, string> = {
  pre_tool: 'Before a tool runs',
  post_tool: 'After a tool ran',
  tool_failed: 'After a tool failed',
  file_edited: 'After a file was changed',
  prompt_submit: 'When you send a message',
  assistant_message: 'When the agent answers',
  turn_end: 'When a turn ends',
  permission_asked: 'When the agent asks you',
  pre_compact: 'Before a long chat is summarised',
  compacted: 'After a long chat was summarised',
  session_start: 'When a chat starts',
  session_end: 'When a chat ends',
  subagent_stop: 'When a helper is done',
};
const FOR_A_TOOL = new Set(['pre_tool', 'post_tool', 'tool_failed']);
const CAN_BLOCK = new Set(['pre_tool', 'prompt_submit']);
const EMPTY: Hook = { number: -1, event: 'pre_tool', tool: '*', command: '', on_failure: 'block', timeout_seconds: 10, enabled: true };

export function Hooks({ workspace, data, change }: ExtensionPart) {
  const [draft, setDraft] = useState<Hook | null>(null);
  return (
    <>
      <p className="text-sm text-gray-500">A hook is a command of yours that runs by itself at a certain moment, in the folder of the chat. Yours hold in every folder.</p>
      {draft
        ? <HookForm draft={draft} events={data.events} workspace={workspace} onSave={async (given) => { if (await change('save-hook', given)) setDraft(null); }} onCancel={() => setDraft(null)} />
        : <button onClick={() => setDraft(EMPTY)} className={MAIN}>New hook</button>}
      {!draft && data.hooks.length > 0 && (
        <Group title="Your hooks">
          {data.hooks.map((hook) => {
            const on = hook.enabled !== false;
            return (
              <div key={`${hook.number} ${hook.command}`} className={`space-y-2 ${CARD}`}>
                <div className="flex flex-wrap items-baseline gap-x-3">
                  <span className="text-gray-100">{WHEN[hook.event] ?? hook.event}</span>
                  {(hook.matcher ?? hook.tool ?? '*') !== '*' && <span className="text-gray-500">for {hook.matcher ?? hook.tool}</span>}
                  <span className={`ml-auto ${on ? 'text-success' : 'text-gray-500'}`}>{on ? 'On' : 'Off'}</span>
                </div>
                <code className="block break-all font-mono text-xs text-gray-300">{hook.command}</code>
                {CAN_BLOCK.has(hook.event) && <p className="text-gray-500">{hook.on_failure === 'warn' ? 'A failure is only told.' : 'A failure stops the action.'}</p>}
                <div className="flex items-center gap-4">
                  <button onClick={() => void change('save-hook', { ...hook, enabled: !on })} className={PLAIN}>{on ? 'Switch off' : 'Switch on'}</button>
                  <button onClick={() => setDraft(hook)} className={QUIET}>Change and try</button>
                  <button onClick={() => void change('remove-hook', hook)} className={QUIET}>Remove</button>
                </div>
              </div>
            );
          })}
        </Group>
      )}
    </>
  );
}

function HookForm({ draft, events, workspace, onSave, onCancel }: {
  draft: Hook;
  events: string[];
  workspace: string;
  onSave: (given: object) => Promise<void>;
  onCancel: () => void;
}) {
  const [hook, setHook] = useState(draft);
  const [tool, setTool] = useState('write_file');
  const [text, setText] = useState('{"path": "docs/notes.md", "content": "x"}');
  const { working, answer, problem, ask } = useTry<{ ran: boolean; blocks: boolean; output: string; files: Tried }>();
  const given = { ...hook, number: draft.number < 0 ? undefined : draft.number, was: draft.command };
  const forTool = FOR_A_TOOL.has(hook.event);
  const withTool = forTool || hook.event === 'file_edited';
  const said = !answer ? '' : !answer.ran ? 'It would not run here' : answer.blocks ? 'It would stop the action' : 'The action would go ahead';
  return (
    <form onSubmit={(e) => { e.preventDefault(); void onSave(given); }} className={`space-y-4 ${FORM}`}>
      <Row label="When">
        <select aria-label="When" value={hook.event} onChange={(e) => setHook({ ...hook, event: e.target.value })} className={FIELD}>
          {events.map((event) => <option key={event} value={event}>{WHEN[event] ?? event}</option>)}
        </select>
      </Row>
      {forTool && (
        <Row label="For which tools" about="A name such as write_file, or with * such as run_*">
          <input required aria-label="For which tools" value={hook.matcher ?? hook.tool ?? '*'} onChange={(e) => setHook({ ...hook, matcher: undefined, tool: e.target.value })} className={FIELD} />
        </Row>
      )}
      <input required autoFocus aria-label="Command" value={hook.command} onChange={(e) => setHook({ ...hook, command: e.target.value })} placeholder="Command, such as python tools/check_names.py" className={`w-full font-mono text-xs ${FIELD}`} />
      {CAN_BLOCK.has(hook.event) && (
        <Row label="When the command fails">
          <select aria-label="When the command fails" value={hook.on_failure ?? 'block'} onChange={(e) => setHook({ ...hook, on_failure: e.target.value as 'block' | 'warn' })} className={FIELD}>
            <option value="block">Stop the action</option>
            <option value="warn">Only tell me</option>
          </select>
        </Row>
      )}
      <Row label="Longest time, in seconds">
        <input type="number" min={1} max={600} aria-label="Longest time, in seconds" value={hook.timeout_seconds ?? 10} onChange={(e) => setHook({ ...hook, timeout_seconds: Number(e.target.value) || 10 })} className={`w-24 ${FIELD}`} />
      </Row>
      {withTool && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-gray-500">Try it with</span>
          <input aria-label="Tool to try it with" value={tool} onChange={(e) => setTool(e.target.value)} className={`w-36 ${FIELD}`} />
          <input aria-label="Arguments to try it with" value={text} onChange={(e) => setText(e.target.value)} className={`min-w-[12rem] flex-1 font-mono text-xs ${FIELD}`} />
        </div>
      )}
      {answer && <Outcome title={said} good={answer.ran && !answer.blocks} output={answer.output} files={answer.files.map((file) => ({ ...file, fits: true }))} />}
      {problem && <Outcome title="It could not be tried" good={false} output="" problem={problem} />}
      <div className="flex flex-wrap items-center gap-4">
        <button className={MAIN}>Save</button>
        <button type="button" disabled={working || !hook.command.trim()} onClick={() => void ask(async () => settingsApi.tryHook(workspace, { ...given, for: tool, arguments: readArguments(text) }))} className={PLAIN}>{working ? 'Running' : 'Try it in a copy'}</button>
        <button type="button" onClick={onCancel} className={QUIET}>Cancel</button>
      </div>
    </form>
  );
}
