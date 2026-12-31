import type { ChatState, Choice, DesignMap, Evidence, FileChange, Forks, Found, GateBoard, GateDecision, KeepPlan, LessonText, LogEvent, OpenChat, RunLog, Trace, Why } from './types';

// A stream of events has to come straight from the backend: the page server would hold it back.
export const BACKEND_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:5000';

export async function askEngine<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api/agent-chat${path}`, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const found = await res.json().catch(() => ({ error: `The backend answered ${res.status} ${res.statusText}.` }));
  if (!res.ok) throw new Error(found.error ?? res.statusText);
  return found as T;
}

const of = (id: string) => `/chats/${encodeURIComponent(id)}`;

export const agentChatApi = {
  open: (id: string, workspace: string, condition: string): Promise<ChatState> =>
    askEngine('POST', '/chats', { id, workspace, condition }),
  now: async (): Promise<OpenChat[]> => (await askEngine<{ chats: OpenChat[] }>('GET', '/chats')).chats,
  saved: async (workspace: string): Promise<Array<{ id: string; title: string; at: string }>> =>
    (await askEngine<{ chats: Array<{ id: string; title: string; at: string }> }>(
      'GET', `/saved?workspace=${encodeURIComponent(workspace)}`,
    )).chats,
  events: (id: string, after: number): EventSource =>
    new EventSource(`${BACKEND_URL}/api/agent-chat${of(id)}/events?after=${after}`),
  forget: (id: string): Promise<void> => askEngine('DELETE', of(id)),

  send: (id: string, text: string, how: 'steer' | 'queue'): Promise<{ how: 'now' | 'steer' | 'queue' }> =>
    askEngine('POST', `${of(id)}/send`, { text, how }),
  stop: (id: string): Promise<{ unsent: string[] }> => askEngine('POST', `${of(id)}/stop`),
  answer: (id: string, question: string, choice: Choice, note: string): Promise<void> =>
    askEngine('POST', `${of(id)}/answer`, { id: question, choice, note }),
  reply: (id: string, question: string, text: string): Promise<void> =>
    askEngine('POST', `${of(id)}/reply`, { id: question, text }),
  settings: (id: string, change: { mode?: string; model?: string }): Promise<ChatState> =>
    askEngine('POST', `${of(id)}/settings`, change),

  planRewind: (id: string, turn: number): Promise<Record<string, unknown>> =>
    askEngine('GET', `${of(id)}/rewind?turn=${turn}`),
  rewind: (id: string, turn: number, files: boolean, conversation: boolean): Promise<{ files: string[] }> =>
    askEngine('POST', `${of(id)}/rewind`, { turn, files, conversation }),
  /** With files of its own, the fork works in a copy of the folder, which ``copy`` names. */
  fork: (id: string, turn: number | undefined, ownFiles: boolean): Promise<{ id: string; copy: string | null }> =>
    askEngine('POST', `${of(id)}/fork`, { turn, own_files: ownFiles }),
  redo: (id: string): Promise<{ files: string[] }> => askEngine('POST', `${of(id)}/redo`),
  changes: async (id: string): Promise<FileChange[]> =>
    (await askEngine<{ files: FileChange[] }>('GET', `${of(id)}/changes`)).files,
  revert: (id: string, path: string): Promise<void> => askEngine('POST', `${of(id)}/revert`, { path }),

  commands: async (id: string): Promise<Record<string, string>> =>
    (await askEngine<{ commands: Record<string, string> }>('GET', `${of(id)}/commands`)).commands,
  files: async (id: string, find: string): Promise<string[]> =>
    (await askEngine<{ files: string[] }>('GET', `${of(id)}/files?find=${encodeURIComponent(find)}`)).files,

  gates: (workspace: string): Promise<GateBoard> =>
    askEngine('GET', `/gates?workspace=${encodeURIComponent(workspace)}`),
  map: (workspace: string): Promise<DesignMap | { here: false }> =>
    askEngine('GET', `/map?workspace=${encodeURIComponent(workspace)}`),
  decideGate: (workspace: string, decision: GateDecision): Promise<GateBoard> =>
    askEngine('POST', '/gates/decide', { workspace, ...decision }),
  gateKey: (workspace: string, role: string, passphrase: string): Promise<GateBoard> =>
    askEngine('POST', '/gates/key', { workspace, role, passphrase }),
  trace: (workspace: string, report: string, number: string): Promise<Trace> =>
    askEngine('GET', `/trace?${new URLSearchParams({ workspace, report, number })}`),

  evidence: (workspace: string, chat: string): Promise<Evidence> =>
    askEngine('GET', `/evidence?${new URLSearchParams({ workspace, chat })}`),
  log: (workspace: string, chat: string, run: string): Promise<RunLog> =>
    askEngine('GET', `/log?${new URLSearchParams({ workspace, chat, run })}`),
  /** What the model was sent in one turn. */
  logRequest: (workspace: string, chat: string, run: string, turn: number): Promise<{ request: unknown }> =>
    askEngine('GET', `/log/request?${new URLSearchParams({ workspace, chat, run, turn: String(turn) })}`),
  folderLog: (workspace: string, name: string): Promise<{ events: LogEvent[] }> =>
    askEngine('GET', `/log/folder?${new URLSearchParams({ workspace, name })}`),
  logFile: (workspace: string, chat: string): string => `${BACKEND_URL}/api/agent-chat/log/download?${new URLSearchParams({ workspace, chat })}`,
  why: (workspace: string, report: string, number: string): Promise<Why> =>
    askEngine('GET', `/why?${new URLSearchParams({ workspace, report, number })}`),
  /** Put changes back in a copy and run the tool again, here or as a job for another computer. */
  tryWhy: (what: 'try' | 'job', workspace: string, report: string, number: string): Promise<Why> =>
    askEngine('POST', `/why/${what}`, { workspace, report, number }),
  learnWhy: (workspace: string, report: string, number: string, proven: string, by: string, text: LessonText): Promise<Why> =>
    askEngine('POST', '/why/learn', { workspace, report, number, proven, by, ...text }),

  makeJob: (workspace: string, tool: string): Promise<GateBoard> => askEngine('POST', '/jobs/make', { workspace, tool }),
  jobFile: (workspace: string, job: string): string => `/api/agent-chat/jobs/${job}?${new URLSearchParams({ workspace })}`,
  // A result can be larger than what the page server passes on.
  jobBack: async (workspace: string, file: File): Promise<GateBoard> => {
    const res = await fetch(`${BACKEND_URL}/api/agent-chat/jobs/back?${new URLSearchParams({ workspace })}`, {
      method: 'POST', headers: { 'Content-Type': 'application/zip' }, body: file,
    });
    const found = await res.json().catch(() => ({ error: `The backend answered ${res.status} ${res.statusText}.` }));
    if (!res.ok) throw new Error(found.error ?? res.statusText);
    return found as GateBoard;
  },

  forks: (workspace: string): Promise<Forks> => askEngine('GET', `/forks?${new URLSearchParams({ workspace })}`),
  planKeep: (workspace: string, fork: string): Promise<KeepPlan> =>
    askEngine('GET', `/forks/${fork}?${new URLSearchParams({ workspace })}`),
  keepFork: (workspace: string, id: string, digest: string, reason: string): Promise<Forks> =>
    askEngine('POST', '/forks/keep', { workspace, id, digest, reason }),
  takeBackFork: (workspace: string): Promise<Forks> => askEngine('POST', '/forks/back', { workspace }),
  removeFork: (workspace: string, id: string): Promise<Forks> => askEngine('POST', '/forks/remove', { workspace, id }),

  search: async (find: string, workspaces: string[]): Promise<Found[]> =>
    (await askEngine<{ chats: Found[] }>('POST', '/search', { find, workspaces })).chats,
};
