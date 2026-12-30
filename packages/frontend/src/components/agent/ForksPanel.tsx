'use client';

import { useState } from 'react';
import { GitFork, RefreshCw } from 'lucide-react';
import { clsx } from 'clsx';
import type { ForksState } from '@/hooks/useForks';
import { agentChatApi } from '@/lib/agentChat/api';
import { limitOf, valueOf } from '@/lib/agentChat/gates';
import type { ForkChat, ForkFolder, ForkNumber, Forks, KeepPlan } from '@/lib/agentChat/types';
import { useOpenChats } from '@/lib/stores/openChatsStore';
import { useSessionStore } from '@/lib/stores/sessionStore';
import { IconButton } from '@/components/shell/Shell';
import { FIELD, MAIN, PLAIN, QUIET } from '@/components/settings/controls';

interface ForksPanelProps {
  state: ForksState;
  /** The chat that is open. */
  open: string | null;
  onOpenChat: (id: string, title: string, copy: string | null) => void;
  onNumber: (report: string, number: string, copy: string | null) => void;
}

/** Which chat came from which, what each fork reached, and which one is kept. */
export function ForksPanel({ state, open, onOpenChat, onNumber }: ForksPanelProps) {
  const { forks, problem, refresh } = state;
  const sessions = useSessionStore((held) => held.sessions);
  if (!forks) return <p className="p-8 text-center text-sm text-gray-500">{problem || 'Looking at the forks'}</p>;
  // The list of chats has the names a person gave.
  const nameOf = (chat: ForkChat) => sessions.find((session) => session.id === chat.id)?.title ?? (chat.title || 'A fork without a message');
  const folderName = (folder: ForkFolder) => {
    const chat = forks.chats.find((item) => item.id === folder.chat);
    return folder.copy === null ? 'The folder itself' : chat ? nameOf(chat) : `Fork ${folder.copy}`;
  };
  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-4xl space-y-8 px-4 pb-12 pt-4 text-sm">
        <div className="flex items-start gap-3">
          <div className="flex-1">
            <h1 className="font-serif text-2xl text-gray-100">Forks</h1>
            <p className="mt-1 text-gray-500">Each fork goes on from the same conversation. Compare what they reached, and keep one.</p>
          </div>
          <IconButton label="Look again" onClick={refresh}><RefreshCw size={15} /></IconButton>
        </div>
        {problem && <p role="alert" className="rounded-xl bg-error/10 px-4 py-2.5 text-error">{problem}</p>}

        <section>
          <Tree chats={forks.chats} parent={null} open={open} nameOf={nameOf} onOpenChat={onOpenChat} />
        </section>

        {forks.folders.length > 1 && <Comparison folders={forks.folders} nameOf={folderName} onNumber={onNumber} />}
        {forks.folders.filter((folder) => folder.copy !== null).map((folder) => (
          <Choice key={folder.copy} folder={folder} name={folderName(folder)} state={state} />
        ))}
        <Choices forks={forks} state={state} />
      </div>
    </div>
  );
}

function Tree({ chats, parent, open, nameOf, onOpenChat }: {
  chats: ForkChat[];
  parent: string | null;
  open: string | null;
  nameOf: (chat: ForkChat) => string;
  onOpenChat: ForksPanelProps['onOpenChat'];
}) {
  const working = useOpenChats((held) => held.chats);
  const mine = chats.filter((chat) => chat.parent === parent);
  if (mine.length === 0) return null;
  return (
    <ul className={clsx(parent !== null && 'ml-4 border-l border-surface-overlay pl-3')}>
      {mine.map((chat) => (
        <li key={chat.id}>
          <button
            onClick={() => onOpenChat(chat.id, nameOf(chat), chat.copy)}
            aria-current={chat.id === open}
            className={clsx('flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left hover:bg-surface-elevated', chat.id === open ? 'bg-surface-elevated text-gray-100' : 'text-gray-300')}
          >
            {chat.parent && <GitFork size={13} className="flex-shrink-0 text-gray-500" />}
            <span className="min-w-0 truncate">{nameOf(chat)}</span>
            <span className="ml-auto flex-shrink-0 text-xs text-gray-500">
              {working[chat.id]?.waiting ? 'needs you, ' : working[chat.id]?.busy ? 'working, ' : ''}
              {chat.copy ? 'own files' : chat.had_files ? 'its files are removed' : 'files of the folder'}
              {`, ${chat.messages} ${chat.messages === 1 ? 'message' : 'messages'}`}
            </span>
          </button>
          <Tree chats={chats} parent={chat.id} open={open} nameOf={nameOf} onOpenChat={onOpenChat} />
        </li>
      ))}
    </ul>
  );
}

function money({ usd, unpriced }: ForkFolder): string {
  if (unpriced === 0) return `$${Number(usd).toFixed(4)}`;
  return Number(usd) === 0 ? 'price unknown' : `$${Number(usd).toFixed(4)} and more`;
}

function Comparison({ folders, nameOf, onNumber }: {
  folders: ForkFolder[];
  nameOf: (folder: ForkFolder) => string;
  onNumber: ForksPanelProps['onNumber'];
}) {
  const [all, setAll] = useState(false);
  const chip = folders.some((folder) => folder.in_force);
  const numbers = folders[0].numbers.map((first) => ({
    first,
    row: folders.map((folder) => folder.numbers.find((item) => item.report === first.report && item.name === first.name)),
  }));
  const differs = (row: Array<ForkNumber | undefined>) => new Set(row.map((item) => item?.value ?? null)).size > 1;
  // Area, timing and power are always there, also when nobody measured them.
  const shown = numbers.filter(({ first, row }) => all || first.unit !== '' || differs(row));
  const head = 'px-3 py-2 text-left align-bottom font-normal';
  const row = (label: string, value: (folder: ForkFolder) => string) => (
    <tr className="border-t border-surface-overlay">
      <th scope="row" className="px-3 py-2 text-left font-normal text-gray-500">{label}</th>
      {folders.map((folder) => <td key={folder.copy ?? ''} className="px-3 py-2 text-gray-300">{value(folder)}</td>)}
    </tr>
  );
  return (
    <section>
      <div className="flex items-baseline justify-between">
        <h2 className="text-base text-gray-100">What each one reached</h2>
        {chip && numbers.length > numbers.filter(({ first, row: held }) => first.unit !== '' || differs(held)).length && (
          <button onClick={() => setAll(!all)} className={QUIET}>{all ? 'Only what differs' : 'Every number'}</button>
        )}
      </div>
      <div className="mt-3 overflow-x-auto rounded-xl border border-surface-overlay bg-surface-card">
        <table className="w-full">
          <thead>
            <tr>
              <th className={head} />
              {folders.map((folder) => (
                <th key={folder.copy ?? ''} scope="col" className={clsx(head, 'min-w-[9rem] max-w-[14rem] text-gray-100')}>{nameOf(folder)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {chip && row('Gates open', (folder) => `${folder.gates[0]} of ${folder.gates[1]}`)}
            {chip && row('Reports good', (folder) => `${folder.reports[0]} of ${folder.reports[1]}`)}
            {chip && shown.map(({ first, row: held }) => (
              <tr key={`${first.report} ${first.name}`} className="border-t border-surface-overlay">
                <th scope="row" className="px-3 py-2 text-left font-normal text-gray-500" title={limitOf(first)}>{first.name.replace(/^./, (letter) => letter.toUpperCase())}</th>
                {held.map((item, index) => (
                  <td key={index} className="px-3 py-2">
                    <button
                      onClick={() => onNumber(first.report, first.name, folders[index].copy)}
                      title="Where it comes from"
                      className={clsx('hover:underline', !item || item.value === null ? 'text-gray-500' : item.good === false ? 'text-error' : item.good ? 'text-success' : 'text-gray-200')}
                    >
                      {item ? valueOf(item) : 'not measured'}
                    </button>
                  </td>
                ))}
              </tr>
            ))}
            {row('Files that differ', (folder) => (folder.changed === null ? '' : String(folder.changed.length)))}
            {row('Cost of its chats', money)}
            {row('Turns and time', (folder) => `${folder.turns} in ${Math.round(folder.seconds)} s`)}
          </tbody>
        </table>
      </div>
      {!chip && <p className="mt-2 text-gray-500">This folder has no specification, so there are no chip results to compare.</p>}
    </section>
  );
}

function Choice({ folder, name, state }: { folder: ForkFolder; name: string; state: ForksState }) {
  const [plan, setPlan] = useState<KeepPlan | null>(null);
  const [reason, setReason] = useState('');
  const [sure, setSure] = useState(false);
  const [working, setWorking] = useState(false);
  const copy = folder.copy!;
  const run = async (work: (workspace: string) => Promise<Forks>) => {
    setWorking(true);
    if (await state.change(work)) { setPlan(null); setReason(''); }
    setWorking(false);
    setSure(false);
  };
  const look = () => void state.look((workspace) => agentChatApi.planKeep(workspace, copy)).then((found) => setPlan(found ?? null));
  const changed = folder.changed ?? [];
  return (
    <section className="rounded-xl border border-surface-overlay bg-surface-card px-4 py-3">
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-[14rem] flex-1">
          <h3 className="text-gray-100">{name}</h3>
          <p className="truncate text-gray-500" title={changed.join('\n')}>
            {changed.length === 0 ? 'The same files as the folder itself' : `${changed.slice(0, 3).join(', ')}${changed.length > 3 ? ` and ${changed.length - 3} more` : ''}`}
          </p>
        </div>
        {!plan && !sure && (
          <>
            <button onClick={look} disabled={changed.length === 0} className={PLAIN}>Keep this one</button>
            <button onClick={() => setSure(true)} className={QUIET}>Remove its files</button>
          </>
        )}
      </div>
      {sure && (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <p className="min-w-[14rem] flex-1 text-gray-300">Its chats go on in the folder itself. The {changed.length} files that differ stay in a zip file under .nailong/copies/{copy}.</p>
          <button disabled={working} onClick={() => void run((workspace) => agentChatApi.removeFork(workspace, copy))} className={PLAIN}>Remove</button>
          <button onClick={() => setSure(false)} className={QUIET}>Cancel</button>
        </div>
      )}
      {plan && (
        <form className="mt-3 space-y-3" onSubmit={(e) => { e.preventDefault(); void run((workspace) => agentChatApi.keepFork(workspace, copy, plan.digest, reason)); }}>
          <p className="text-gray-300">
            {plan.write.length} {plan.write.length === 1 ? 'file' : 'files'} of the folder itself {plan.write.length === 1 ? 'becomes' : 'become'} those of this fork{plan.delete.length > 0 && `, and ${plan.delete.length} ${plan.delete.length === 1 ? 'goes' : 'go'} away`}. Nothing is merged, so that the results still belong to the design. You can take the choice back.
          </p>
          {plan.lost.length > 0 && (
            <p className="text-warning">The folder itself changed too since the fork. This work is replaced: {plan.lost.slice(0, 6).join(', ')}{plan.lost.length > 6 && ` and ${plan.lost.length - 6} more`}.</p>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <input autoFocus required value={reason} onChange={(e) => setReason(e.target.value)} aria-label="Why this one" placeholder="Why this one?" className={`min-w-[14rem] flex-1 ${FIELD}`} />
            <button disabled={working} className={MAIN}>Keep it</button>
            <button type="button" onClick={() => setPlan(null)} className={QUIET}>Cancel</button>
          </div>
        </form>
      )}
    </section>
  );
}

const DID = { kept: 'Kept', 'taken back': 'Took back', removed: 'Removed the files of' };

function Choices({ forks, state }: { forks: Forks; state: ForksState }) {
  if (forks.choices.length === 0) return null;
  return (
    <section>
      <div className="flex items-baseline justify-between">
        <h2 className="text-base text-gray-100">What you chose</h2>
        {forks.can_take_back && (
          <button onClick={() => void state.change(agentChatApi.takeBackFork)} className={QUIET}>Take the last choice back</button>
        )}
      </div>
      <ul className="mt-2 space-y-1.5">
        {forks.choices.map((choice, index) => (
          <li key={index} className="flex gap-3">
            <time className="w-40 flex-shrink-0 text-gray-500">{new Date(choice.at).toLocaleString()}</time>
            <span className="text-gray-300">{DID[choice.kind]} fork {choice.copy}{choice.reason && `: ${choice.reason}`}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
