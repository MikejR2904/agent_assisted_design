import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { v4 as uuidv4 } from 'uuid';
import type { ExperimentalCondition, Gate, Attachment } from '@agent_design/shared/types';
import type { ChatMessage } from './chatStore';

export interface GateApproval {
  approved: boolean;
  timestamp?: string;
  note?: string;
}

export interface ChatSession {
  id: string;
  projectId: string | null;
  /** The folder the agent works in, as lib/workspace.ts names it. Chats from before have none. */
  workspace?: string;
  title: string; // Auto-derived from first user message
  condition: ExperimentalCondition;
  currentGate: Gate;
  messages: ChatMessage[];
  attachments: Attachment[];
  createdAt: string;
  updatedAt: string;
  totalTokens: number;
  gatesCompleted: Gate[];
  gateApprovals: Record<Gate, GateApproval>;
}

interface SessionStore {
  sessions: ChatSession[];
  activeSessionId: string | null;
  activeCondition: ExperimentalCondition;

  // Session management
  createSession: (opts?: { condition?: ExperimentalCondition; projectId?: string; workspace?: string }) => ChatSession;
  /** Go on with a chat whose record lies in the folder but which this browser does not list. */
  openSaved: (id: string, title: string, workspace: string) => void;
  /** Go on in a copy of a chat, which the engine made under this id, in the folder it works in. */
  openFork: (from: ChatSession, id: string, workspace: string) => void;
  /** The files of these forks are gone: their chats go on in the folder they came from. */
  leaveForks: (copies: string[]) => void;
  /** Choose the folder of the open chat, or of a new one when that chat has begun. */
  setWorkspace: (workspace: string) => void;
  switchSession: (id: string) => void;
  deleteSession: (id: string) => void;
  renameSession: (id: string, title: string) => void;
  setProjectId: (sessionId: string, projectId: string | null) => void;

  // Active session mutations
  setCondition: (c: ExperimentalCondition) => void;
  setGate: (gate: Gate) => void;
  addMessage: (msg: ChatMessage) => void;
  updateLastMessage: (updater: (msg: ChatMessage) => ChatMessage) => void;
  /** Drops the given message and everything after it (chronologically) from the active
   * session — the client-side half of the "edit & truncate" chat-edit flow. */
  truncateMessagesFrom: (messageId: string) => void;
  updateTokens: (delta: number) => void;
  completeGate: (gate: Gate) => void;
  setGateApproval: (gate: Gate, approval: GateApproval) => void;

  // Attachment management
  addAttachment: (sessionId: string, attachment: Attachment) => void;
  removeAttachment: (sessionId: string, attachmentId: string) => void;

  // Derived helpers
  getActiveSession: () => ChatSession | null;
  getSessionsByProject: (projectId: string) => ChatSession[];
  getUnaffiliatedSessions: () => ChatSession[];
}

function generateTitle(firstUserMessage: string): string {
  const trimmed = firstUserMessage.trim();
  if (trimmed.length <= 40) return trimmed;
  return trimmed.slice(0, 37) + '…';
}

const UNTITLED = 'New session';
const projectOf = (workspace: string) =>
  workspace.startsWith('project:') ? workspace.slice('project:'.length).split('#')[0] : null;

function newSession(condition: ExperimentalCondition, workspace: string): ChatSession {
  const now = new Date().toISOString();
  return {
    id: uuidv4(),
    projectId: projectOf(workspace),
    workspace,
    title: UNTITLED,
    condition,
    currentGate: 'G1',
    messages: [],
    attachments: [],
    createdAt: now,
    updatedAt: now,
    totalTokens: 0,
    gatesCompleted: [],
    gateApprovals: {
      G1: { approved: false },
      G2: { approved: false },
      G3: { approved: false },
      G4: { approved: false },
    },
  };
}

export const useSessionStore = create<SessionStore>()(
  persist(
    (set, get) => ({
      sessions: [],
      activeSessionId: null,
      activeCondition: 'agent-assisted',

      createSession: ({ condition, projectId, workspace } = {}) => {
        const c = condition ?? get().activeCondition;
        const session = newSession(c, workspace ?? (projectId ? `project:${projectId}` : c));
        set((state) => ({
          sessions: [session, ...state.sessions],
          activeSessionId: session.id,
        }));
        return session;
      },

      openSaved: (id, title, workspace) => {
        const session = { ...newSession(get().activeCondition, workspace), id, title };
        set((state) => ({
          sessions: [session, ...state.sessions.filter((s) => s.id !== id)],
          activeSessionId: id,
        }));
      },

      openFork: (from, id, workspace) => {
        // In front, because the list cuts long titles at the end.
        const first = from.title.replace(/^Fork( \d+)? of /, '');
        const taken = new Set(get().sessions.map((s) => s.title));
        let title = `Fork of ${first}`;
        for (let number = 2; taken.has(title); number += 1) title = `Fork ${number} of ${first}`;
        const session = { ...newSession(from.condition, workspace), id, title };
        set((state) => ({ sessions: [session, ...state.sessions], activeSessionId: id }));
      },

      leaveForks: (copies) => {
        const gone = (session: ChatSession) => copies.includes(session.workspace?.split('#')[1] ?? '');
        if (!get().sessions.some(gone)) return;
        set((state) => ({
          sessions: state.sessions.map((s) => (gone(s) ? { ...s, workspace: s.workspace!.split('#')[0] } : s)),
        }));
      },

      setWorkspace: (workspace) => {
        const active = get().getActiveSession();
        if (!active || active.title !== UNTITLED) {
          get().createSession({ workspace });
          return;
        }
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === active.id ? { ...s, workspace, projectId: projectOf(workspace) } : s,
          ),
        }));
      },

      switchSession: (id) => {
        set({ activeSessionId: id });
      },

      deleteSession: (id) => {
        set((state) => {
          const remaining = state.sessions.filter((s) => s.id !== id);
          const newActive =
            state.activeSessionId === id
              ? (remaining[0]?.id ?? null)
              : state.activeSessionId;
          return { sessions: remaining, activeSessionId: newActive };
        });
      },

      renameSession: (id, title) => {
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === id ? { ...s, title } : s,
          ),
        }));
      },

      setProjectId: (sessionId, projectId) => {
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === sessionId ? { ...s, projectId } : s,
          ),
        }));
      },

      setCondition: (c) => {
        // The open chat changes its condition but keeps its folder, unless it has not begun and
        // has the folder of the old condition.
        set((state) => ({
          activeCondition: c,
          sessions: state.sessions.map((s) => {
            if (s.id !== state.activeSessionId) return s;
            const kept = s.workspace ?? (s.projectId ? `project:${s.projectId}` : s.condition);
            const moves = s.title === UNTITLED && kept === s.condition;
            return { ...s, condition: c, workspace: moves ? c : kept };
          }),
        }));
      },

      setGate: (gate) => {
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === state.activeSessionId
              ? { ...s, currentGate: gate, updatedAt: new Date().toISOString() }
              : s,
          ),
        }));
      },

      addMessage: (msg) => {
        set((state) => {
          const updated = state.sessions.map((s) => {
            if (s.id !== state.activeSessionId) return s;
            // Auto-title from first user message
            const isFirstUser =
              msg.role === 'user' && s.messages.filter((m) => m.role === 'user').length === 0;
            return {
              ...s,
              messages: [...s.messages, msg],
              title: isFirstUser ? generateTitle(msg.content) : s.title,
              updatedAt: new Date().toISOString(),
            };
          });
          return { sessions: updated };
        });
      },

      updateLastMessage: (updater) => {
        set((state) => ({
          sessions: state.sessions.map((s) => {
            if (s.id !== state.activeSessionId) return s;
            if (s.messages.length === 0) return s;
            const msgs = [...s.messages];
            msgs[msgs.length - 1] = updater(msgs[msgs.length - 1]);
            return { ...s, messages: msgs, updatedAt: new Date().toISOString() };
          }),
        }));
      },

      truncateMessagesFrom: (messageId) => {
        set((state) => ({
          sessions: state.sessions.map((s) => {
            if (s.id !== state.activeSessionId) return s;
            const idx = s.messages.findIndex((m) => m.id === messageId);
            if (idx === -1) return s;
            return { ...s, messages: s.messages.slice(0, idx), updatedAt: new Date().toISOString() };
          }),
        }));
      },

      updateTokens: (delta) => {
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === state.activeSessionId
              ? { ...s, totalTokens: s.totalTokens + delta }
              : s,
          ),
        }));
      },

      completeGate: (gate) => {
        set((state) => ({
          sessions: state.sessions.map((s) => {
            if (s.id !== state.activeSessionId) return s;
            if (s.gatesCompleted.includes(gate)) return s;
            return { ...s, gatesCompleted: [...s.gatesCompleted, gate] };
          }),
        }));
      },

      setGateApproval: (gate, approval) => {
        set((state) => ({
          sessions: state.sessions.map((s) => {
            if (s.id !== state.activeSessionId) return s;
            // Sessions persisted before gateApprovals existed may not have the field yet.
            const existing = s.gateApprovals ?? { G1: { approved: false }, G2: { approved: false }, G3: { approved: false }, G4: { approved: false } };
            return { ...s, gateApprovals: { ...existing, [gate]: approval } };
          }),
        }));
      },

      addAttachment: (sessionId, attachment) => {
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === sessionId
              ? { ...s, attachments: [...s.attachments, attachment] }
              : s,
          ),
        }));
      },

      removeAttachment: (sessionId, attachmentId) => {
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === sessionId
              ? { ...s, attachments: s.attachments.filter((a) => a.id !== attachmentId) }
              : s,
          ),
        }));
      },

      getActiveSession: () => {
        const { sessions, activeSessionId } = get();
        return sessions.find((s) => s.id === activeSessionId) ?? null;
      },

      getSessionsByProject: (projectId) => {
        return get().sessions.filter((s) => s.projectId === projectId);
      },

      getUnaffiliatedSessions: () => {
        return get().sessions.filter((s) => s.projectId === null);
      },
    }),
    {
      name: 'workbench-sessions',
      // Don't persist isStreaming flags
      partialize: (state) => ({
        ...state,
        sessions: state.sessions.map((s) => ({
          ...s,
          messages: s.messages.map(({ isStreaming: _s, ...m }) => m),
        })),
      }),
    },
  ),
);