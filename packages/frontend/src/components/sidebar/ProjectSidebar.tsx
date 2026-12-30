'use client';

import { useState } from 'react';
import {
  FolderOpen, Plus, ChevronRight, ChevronDown,
  Trash2, Edit2, Check, X, Settings, GitFork,
} from 'lucide-react';
import { useProjectStore } from '@/lib/stores/projectStore';
import { useSessionStore } from '@/lib/stores/sessionStore';
import { useAgentStore } from '@/lib/stores/agentStore';
import { useOpenChats } from '@/lib/stores/openChatsStore';
import { agentChatApi } from '@/lib/agentChat/api';
import { forkOf } from '@/lib/workspace';
import type { Project, ExperimentalCondition } from '@agent_design/shared/types';
import { EXPERIMENTAL_CONDITIONS } from '@agent_design/shared/constants';
import { clsx } from 'clsx';

// Helpers
function relTime(iso: string): string {
  const d = Date.now() - new Date(iso).getTime();
  const m = Math.floor(d / 60_000);
  if (m < 1) return 'now';
  if (m < 60) return `${m}m`;
  const h = Math.floor(d / 3_600_000);
  if (h < 24) return `${h}h`;
  return `${Math.floor(d / 86_400_000)}d`;
}

const CONDITION_SHORT: Record<ExperimentalCondition, string> = {
  manual: 'manual', nhil: 'NHIL', hitl: 'HITL', 'agent-assisted': '',
};
// New Project modal
function NewProjectModal({ onClose }: { onClose: () => void }) {
  const [name, setName] = useState('');
  const [desc, setDesc] = useState('');
  const { createProject } = useProjectStore();

  const handleCreate = () => {
    if (!name.trim()) return;
    createProject(name, desc);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-surface-raised border border-surface-overlay rounded-xl w-full max-w-sm shadow-2xl">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-surface-overlay">
          <div className="flex items-center gap-2">
            <FolderOpen size={14} className="text-accent" />
            <span className="text-sm text-gray-200">New Project</span>
          </div>
          <button onClick={onClose} className="text-gray-600 hover:text-gray-100"><X size={14} /></button>
        </div>
        <div className="px-5 py-4 space-y-3">
          <div>
            <label className="block text-[11px] text-gray-500 mb-1.5">Name *</label>
            <input
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleCreate()}
              placeholder="e.g. Tensor PE Design"
              className="w-full bg-surface border border-surface-overlay text-gray-200 text-xs px-3 py-2 rounded focus:outline-none focus:border-accent/60 placeholder:text-gray-700"
            />
          </div>
          <div>
            <label className="block text-[11px] text-gray-500 mb-1.5">Description</label>
            <textarea
              value={desc}
              onChange={(e) => setDesc(e.target.value)}
              placeholder="Optional: goals, constraints, design notes…"
              rows={2}
              className="w-full bg-surface border border-surface-overlay text-gray-200 text-xs px-3 py-2 rounded focus:outline-none focus:border-accent/60 placeholder:text-gray-700 resize-none"
            />
          </div>
        </div>
        <div className="flex justify-end gap-2 px-5 py-3 border-t border-surface-overlay">
          <button onClick={onClose} className="px-3 py-1.5 text-xs text-gray-500 hover:text-gray-100 border border-surface-overlay rounded transition-colors">
            Cancel
          </button>
          <button
            onClick={handleCreate}
            disabled={!name.trim()}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs bg-accent hover:bg-accent-hover text-on-accent rounded disabled:opacity-40 transition-colors"
          >
            <Plus size={12} /> Create
          </button>
        </div>
      </div>
    </div>
  );
}

// Project settings panel
function ProjectSettings({ project, onClose }: { project: Project; onClose: () => void }) {
  const { updateProject, addAgentToProject, removeAgentFromProject } = useProjectStore();
  const { agents } = useAgentStore();
  const [name, setName] = useState(project.name);
  const [desc, setDesc] = useState(project.description);
  const [condition, setCondition] = useState<ExperimentalCondition>(project.condition);

  const save = () => {
    updateProject(project.id, { name, description: desc, condition });
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60">
      <div className="bg-surface-raised border border-surface-overlay rounded-xl w-full max-w-md shadow-2xl max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-surface-overlay sticky top-0 bg-surface-raised">
          <div className="flex items-center gap-2">
            <Settings size={13} className="text-accent" />
            <span className="text-sm text-gray-200">Project Settings</span>
          </div>
          <button onClick={onClose}><X size={14} className="text-gray-600 hover:text-gray-100" /></button>
        </div>

        <div className="px-5 py-4 space-y-4">
          {/* Color dot */}
          <div className="flex items-center gap-2">
            <div className="w-4 h-4 rounded-full flex-shrink-0" style={{ background: project.color }} />
            <span className="text-[11px] text-gray-600">Project color (auto-assigned)</span>
          </div>

          <Field label="Name">
            <input value={name} onChange={(e) => setName(e.target.value)} className={inputCls} />
          </Field>

          <Field label="Description">
            <textarea value={desc} onChange={(e) => setDesc(e.target.value)} rows={2} className={clsx(inputCls, 'resize-none')} />
          </Field>

          <Field label="Default Condition">
            <select value={condition} onChange={(e) => setCondition(e.target.value as ExperimentalCondition)} className={clsx(inputCls, 'appearance-none')}>
              {Object.values(EXPERIMENTAL_CONDITIONS).map((c) => (
                <option key={c.id} value={c.id}>{c.label}</option>
              ))}
            </select>
          </Field>

          <Field label="Scoped Agents">
            <div className="space-y-1.5">
              {agents.length === 0
                ? <p className="text-[11px] text-gray-600">No agents configured</p>
                : agents.map((agent) => {
                    const isLinked = project.agentIds.includes(agent.id);
                    return (
                      <label key={agent.id} className="flex items-center gap-2 cursor-pointer group">
                        <div
                          className={clsx(
                            'w-4 h-4 rounded border flex items-center justify-center transition-colors',
                            isLinked ? 'bg-accent border-accent' : 'border-gray-600 group-hover:border-gray-400',
                          )}
                          onClick={() =>
                            isLinked
                              ? removeAgentFromProject(project.id, agent.id)
                              : addAgentToProject(project.id, agent.id)
                          }
                        >
                          {isLinked && <Check size={10} className="text-gray-100" />}
                        </div>
                        <span className="text-[11px] text-gray-400">{agent.name}</span>
                        <span className="text-[11px] text-gray-600 truncate">{agent.roleDescription}</span>
                      </label>
                    );
                  })}
            </div>
          </Field>
        </div>

        <div className="flex justify-end gap-2 px-5 py-3 border-t border-surface-overlay">
          <button onClick={onClose} className="px-3 py-1.5 text-xs text-gray-500 border border-surface-overlay rounded hover:text-gray-100">Cancel</button>
          <button onClick={save} className="px-3 py-1.5 text-xs bg-accent hover:bg-accent-hover text-on-accent rounded">Save</button>
        </div>
      </div>
    </div>
  );
}

/** Removes the chat here and in the folder it worked in. The records of its runs stay there. */
function removeChat(id: string) {
  if (useOpenChats.getState().chats[id]) void agentChatApi.forget(id).catch(() => undefined);
  useSessionStore.getState().deleteSession(id);
}

// Session row
function SessionRow({
  session, isActive, onSelect, onDelete, onRename,
}: {
  session: { id: string; workspace?: string; title: string; condition: ExperimentalCondition; currentGate: string; updatedAt: string; messages: unknown[] };
  isActive: boolean;
  onSelect: () => void;
  onDelete: () => void;
  onRename: (t: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [val, setVal] = useState(session.title);
  const [confirmDel, setConfirmDel] = useState(false);
  const open = useOpenChats((state) => state.chats[session.id]);

  const commit = () => {
    if (val.trim()) onRename(val.trim());
    setEditing(false);
  };

  return (
    <div
      onClick={!editing ? onSelect : undefined}
      className={clsx(
        'group relative mx-2 flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-sm transition-colors',
        isActive ? 'bg-surface-elevated text-gray-100' : 'text-gray-400 hover:bg-surface-elevated',
      )}
    >
      <div className="flex min-w-0 flex-1 items-center gap-1.5">
        {editing ? (
          <div className="flex items-center gap-1 flex-1" onClick={(e) => e.stopPropagation()}>
            <input
              autoFocus value={val}
              onChange={(e) => setVal(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter') commit(); if (e.key === 'Escape') setEditing(false); }}
              className="flex-1 min-w-0 bg-surface border border-accent/40 rounded px-1.5 py-0.5 text-[11px] text-gray-100 focus:outline-none"
            />
            <button onClick={commit}><Check size={10} className="text-success" /></button>
            <button onClick={() => setEditing(false)}><X size={10} className="text-gray-500" /></button>
          </div>
        ) : (
          <>
            {session.workspace && forkOf(session.workspace) && <GitFork size={12} className="flex-shrink-0 text-gray-500" aria-label="A fork with its own files" />}
            <span className="truncate">{session.title}</span>
          </>
        )}
      </div>
      {!editing && (
        <span className="flex flex-shrink-0 items-center gap-1.5 text-xs text-gray-500 group-hover:invisible">
          {CONDITION_SHORT[session.condition]}
          {open?.waiting ? <span className="text-accent">needs you</span>
            : open?.busy ? <span>working</span> : relTime(session.updatedAt)}
        </span>
      )}
      {!editing && (
        <div className="absolute right-1.5 top-1/2 -translate-y-1/2 hidden group-hover:flex items-center gap-0.5 rounded pl-1" onClick={(e) => e.stopPropagation()}>
          <button onClick={() => { setVal(session.title); setEditing(true); }} className="p-1 text-gray-600 hover:text-gray-300"><Edit2 size={10} /></button>
          {confirmDel
            ? <><button onClick={onDelete} className="text-[11px] text-error px-1">del?</button><button onClick={() => setConfirmDel(false)}><X size={9} className="text-gray-600" /></button></>
            : <button onClick={() => setConfirmDel(true)} className="p-1 text-gray-600 hover:text-error"><Trash2 size={10} /></button>
          }
        </div>
      )}
    </div>
  );
}

// Project group 
function ProjectGroup({ project }: { project: Project }) {
  const [expanded, setExpanded] = useState(true);
  const [showSettings, setShowSettings] = useState(false);
  const [confirmDel, setConfirmDel] = useState(false);

  const { activeSessionId, switchSession, renameSession, getSessionsByProject, createSession } = useSessionStore();
  const { deleteProject, setActiveProject, activeProjectId } = useProjectStore();

  const sessions = getSessionsByProject(project.id);
  const isActiveProject = project.id === activeProjectId;

  const handleNewSession = (e: React.MouseEvent) => {
    e.stopPropagation();
    setActiveProject(project.id);
    createSession({ condition: project.condition, projectId: project.id });
  };

  return (
    <div className="mb-3">
      {/* Project header row */}
      <div
        className={clsx(
          'group mx-2 flex h-8 cursor-pointer items-center gap-1.5 rounded-lg px-2 text-gray-500 hover:text-gray-200',
        )}
        onClick={() => { setActiveProject(project.id); setExpanded(!expanded); }}
      >
        <button className="flex-shrink-0" aria-label={expanded ? 'Hide its chats' : 'Show its chats'} onClick={(e) => { e.stopPropagation(); setExpanded(!expanded); }}>
          {expanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
        </button>
        <span className={clsx('flex-1 truncate text-xs', isActiveProject && 'text-gray-300')}>{project.name}</span>

        {/* Actions — appear on hover */}
        <div className="hidden group-hover:flex items-center gap-0.5" onClick={(e) => e.stopPropagation()}>
          <button onClick={handleNewSession} className="p-1 text-gray-600 hover:text-accent" title="New session in project">
            <Plus size={11} />
          </button>
          <button onClick={() => setShowSettings(true)} className="p-1 text-gray-600 hover:text-gray-300" title="Project settings">
            <Settings size={11} />
          </button>
          {confirmDel
            ? <><button onClick={() => deleteProject(project.id)} className="text-[11px] text-error px-1">del?</button><button onClick={() => setConfirmDel(false)}><X size={9} className="text-gray-600" /></button></>
            : <button onClick={() => setConfirmDel(true)} className="p-1 text-gray-600 hover:text-error"><Trash2 size={11} /></button>
          }
        </div>
      </div>

      {/* Session list */}
      {expanded && (
        <div>
          {sessions.length === 0 ? (
            <div
              className="mx-2 cursor-pointer px-2 py-1.5 text-sm text-gray-500 hover:text-gray-200"
              onClick={handleNewSession}
            >
              Start the first chat
            </div>
          ) : (
            sessions.map((s) => (
              <SessionRow
                key={s.id}
                session={s}
                isActive={s.id === activeSessionId}
                onSelect={() => switchSession(s.id)}
                onDelete={() => removeChat(s.id)}
                onRename={(t) => renameSession(s.id, t)}
              />
            ))
          )}
        </div>
      )}

      {showSettings && (
        <ProjectSettings project={project} onClose={() => setShowSettings(false)} />
      )}
    </div>
  );
}

// Inbox: unaffiliated sessions
function InboxGroup() {
  const [expanded, setExpanded] = useState(true);
  const { activeSessionId, switchSession, renameSession, getUnaffiliatedSessions } = useSessionStore();
  const sessions = getUnaffiliatedSessions();

  if (sessions.length === 0) return null;

  return (
    <div className="mb-3">
      <div
        className="mx-2 flex h-8 cursor-pointer items-center gap-1.5 rounded-lg px-2 text-gray-500 hover:text-gray-200"
        onClick={() => setExpanded(!expanded)}
      >
        {expanded ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
        <span className="flex-1 text-xs">Without a project</span>
      </div>
      {expanded && sessions.map((s) => (
        <SessionRow
          key={s.id}
          session={s}
          isActive={s.id === activeSessionId}
          onSelect={() => switchSession(s.id)}
          onDelete={() => removeChat(s.id)}
          onRename={(t) => renameSession(s.id, t)}
        />
      ))}
    </div>
  );
}

// Root component
export function ProjectSidebar() {
  const [showNewProject, setShowNewProject] = useState(false);
  const { projects } = useProjectStore();

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="flex-1 overflow-y-auto pt-1">
        {projects.map((p) => <ProjectGroup key={p.id} project={p} />)}
        <InboxGroup />
        <button onClick={() => setShowNewProject(true)} className="mx-2 flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-xs text-gray-500 hover:text-gray-200">
          <Plus size={12} /> New project
        </button>
      </div>

      {showNewProject && <NewProjectModal onClose={() => setShowNewProject(false)} />}
    </div>
  );
}

// Helpers
const inputCls = 'w-full bg-surface border border-surface-overlay text-gray-200 text-xs px-3 py-2 rounded focus:outline-none focus:border-accent/60 placeholder:text-gray-600';

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <label className="block text-[11px] text-gray-500">{label}</label>
      {children}
    </div>
  );
}