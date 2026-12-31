'use client';

import { useEffect, useState } from 'react';
import { clsx } from 'clsx';
import toast from 'react-hot-toast';
import { EXPERIMENTAL_CONDITIONS } from '@agent_design/shared/constants';
import { agentChatApi } from '@/lib/agentChat/api';
import { useProjectStore } from '@/lib/stores/projectStore';
import { useSessionStore } from '@/lib/stores/sessionStore';
import { REPOSITORY, useWorkspace } from '@/lib/workspace';

const TASKS: Record<'chip' | 'other', string[]> = {
  chip: [
    'What keeps the first gate shut? Tell me what I would have to decide.',
    'Go through the specification and list what a designer could not build from it.',
    'Write a small model in model/ for one block of the specification and compare it with the text.',
  ],
  other: [
    'Look at this project and tell me what is in it.',
    'Write a parameterised synchronous FIFO in SystemVerilog with a testbench.',
    'Review the Verilog in this folder for latches, width mismatches and missing resets.',
  ],
};

/** Shown before the first message: where to work, what to ask, and what was asked there before. */
export function StartHere({ onTask }: { onTask: (text: string) => void }) {
  const { projects, createProject } = useProjectStore();
  const { sessions, activeCondition, setWorkspace, openSaved } = useSessionStore();
  const workspace = useWorkspace();
  const [folder, setFolder] = useState<string | null>(null);
  const [saved, setSaved] = useState<Array<{ id: string; title: string; at: string }>>([]);

  useEffect(() => {
    let left = false;
    setSaved([]);
    agentChatApi.saved(workspace).then((found) => { if (!left) setSaved(found); }).catch(() => undefined);
    return () => { left = true; };
  }, [workspace]);

  const openFolder = async () => {
    const path = folder?.trim();
    if (!path) return;
    try {
      const name = path.split(/[\\/]/).filter(Boolean).pop() ?? path;
      const project = await createProject(name, '', path);
      setWorkspace(`project:${project.id}`);
      setFolder(null);
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  const places = [
    { key: REPOSITORY, name: 'The chip design', about: 'The specification, model and gates in this repository' },
    { key: activeCondition as string, name: 'An empty workspace', about: `The folder of the condition ${EXPERIMENTAL_CONDITIONS[activeCondition].label}` },
    ...projects.map((project) => ({ key: `project:${project.id}`, name: project.name, about: project.workspaceDir })),
  ];
  const earlier = saved.filter((chat) => !sessions.some((session) => session.id === chat.id)).slice(0, 5);

  return (
    <div className="mt-5 text-sm">
      <div className="flex flex-wrap items-baseline gap-x-5 gap-y-1.5 px-1" role="group" aria-label="Where to work">
        <span className="text-gray-500">Work in</span>
        {places.map(({ key, name, about }) => (
          <button
            key={key}
            onClick={() => setWorkspace(key)}
            aria-pressed={workspace === key}
            title={about}
            className={clsx('max-w-[14rem] truncate border-b-2', workspace === key ? 'border-accent text-gray-100' : 'border-transparent text-gray-500 hover:text-gray-200')}
          >
            {name}
          </button>
        ))}
        {folder === null ? (
          <button onClick={() => setFolder('')} className="text-gray-500 underline decoration-surface-overlay underline-offset-4 hover:text-gray-200">
            Open another folder
          </button>
        ) : (
          <form onSubmit={(e) => { e.preventDefault(); void openFolder(); }} className="flex w-full items-center gap-2 rounded-xl border border-gray-700 bg-surface-card p-1.5">
            <input
              autoFocus
              value={folder}
              onChange={(e) => setFolder(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Escape') setFolder(null); }}
              aria-label="Path of the folder"
              placeholder="Whole path, such as C:\designs\uart"
              className="min-w-0 flex-1 bg-transparent px-2 py-1 text-sm text-gray-200 placeholder:text-gray-600 focus:outline-none"
            />
            <button className="rounded-lg bg-accent px-3 py-1 text-sm text-on-accent hover:bg-accent-hover">Open</button>
          </form>
        )}
      </div>

      <div className="mt-10">
        {TASKS[workspace === REPOSITORY ? 'chip' : 'other'].map((task) => (
          <button key={task} onClick={() => onTask(task)} className="block w-full px-1 py-1.5 text-left text-gray-400 hover:text-gray-100">{task}</button>
        ))}
      </div>

      {earlier.length > 0 && (
        <>
          <h2 className="mt-8 px-1 text-gray-500">Earlier chats in this folder</h2>
          <div className="mt-2 space-y-1">
            {earlier.map((chat) => (
              <button key={chat.id} onClick={() => openSaved(chat.id, chat.title, workspace)} className="flex w-full items-center gap-2 px-1 py-1.5 text-left text-gray-400 hover:text-gray-100">
                <span className="truncate">{chat.title}</span>
                <span className="ml-auto flex-shrink-0 text-xs text-gray-600">{new Date(chat.at).toLocaleString()}</span>
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
