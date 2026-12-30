// What tools/flow_agent sends. Kept events have a number; the others are only passed on.
export interface FileChange {
  path: string;
  how: 'created' | 'changed' | 'deleted';
  added: number;
  removed: number;
  diff: string;
  left_out?: number;
}

export type Choice = 'once' | 'session' | 'always' | 'no';

export interface Todo {
  content: string;
  status: string;
}

export interface ChatState {
  id: string;
  project: string;
  condition: string;
  busy: boolean;
  waiting: number;
  /** Messages that are sent when the agent is done. */
  queued?: string[];
  problem: string;
  mode?: string;
  model?: string;
  modes?: string[];
  models?: string[];
  sandbox?: string;
  spent?: string;
  turns_without_price?: number;
  budget?: string | null;
  can_redo?: boolean;
}

interface Kept {
  seq: number;
  at: string;
  /** It happened in the chat that this one was forked from. */
  copied?: boolean;
}

export type KeptEvent = Kept & (
  | { type: 'user'; text: string; how: 'prompt' | 'steer' }
  | { type: 'turn_start'; prompt: number | null; before: number; checkpoint: number }
  | { type: 'text'; text: string }
  | { type: 'tool_start'; tool: string; arguments: Record<string, unknown> }
  | { type: 'tool_end'; call: number; status: string; output: string; left_out?: number; files: FileChange[]; seconds?: number }
  | { type: 'ask'; id: string; tool: string; subject: string; description: string; choices: Choice[] }
  | { type: 'question'; id: string; text: string }
  | { type: 'answered'; id: string; choice: string; text: string }
  | { type: 'todos'; items: Todo[] }
  | { type: 'notice'; text: string; level: 'info' | 'error' }
  | { type: 'settings'; mode: string; model: string }
  /** What a turn cost with its helpers, and how many calls had no known price. */
  | { type: 'paid'; usd: string; unpriced: number }
  | { type: 'session'; id: string }
  | { type: 'forked'; chat: string }
  | { type: 'rewound'; to: number; checkpoint: number; files: string[] | null; conversation: boolean }
  | { type: 'turn_end'; status: string; seconds: number; reason?: string | null; code?: string | null; steps?: number; cost?: unknown }
);

export type PassedEvent =
  | ({ type: 'state' } & ChatState)
  | { type: 'text_piece' | 'text_so_far' | 'thinking_piece' | 'output_piece' | 'held'; text: string };

export type ChatEvent = KeptEvent | PassedEvent;

type Item<T extends KeptEvent['type']> = Extract<KeptEvent, { type: T }>;

export interface ToolStep {
  kind: 'tool';
  seq: number;
  tool: string;
  arguments: Record<string, unknown>;
  end?: Item<'tool_end'>;
}

export type TimelineItem =
  | { kind: 'user'; seq: number; at: string; text: string; how: 'prompt' | 'steer'; turn?: number; gone?: boolean; copied?: boolean }
  | { kind: 'text'; seq: number; text: string }
  | ToolStep
  | { kind: 'ask'; seq: number; ask: Item<'ask'>; answer?: Item<'answered'> }
  | { kind: 'question'; seq: number; question: Item<'question'>; answer?: Item<'answered'> }
  | { kind: 'notice'; seq: number; text: string; level: 'info' | 'error' }
  | { kind: 'end'; seq: number; end: Item<'turn_end'> }
  | { kind: 'forked'; seq: number }
  | { kind: 'rewound'; seq: number; files: number | null; conversation: boolean };

export interface GateNumber {
  name: string;
  /** Null when no valid report gives it. */
  value: number | null;
  must: '<=' | '>=' | '==';
  /** A name when the limit is a value of the specification that is not there yet. */
  limit: number | string;
  unit: string;
  source: string;
  good: boolean | null;
  waived: boolean;
}

export interface GateReport {
  name: string;
  file: string;
  tool: string;
  /** Whether the agent of a chat can run this tool. */
  in_chat: boolean;
  state: 'planned' | 'good' | 'limit' | 'missing' | 'old' | 'touched' | 'unfinished' | 'unread';
  text: string;
  numbers: GateNumber[];
}

export interface FlowGate {
  id: string;
  title: string;
  asks: string;
  opens: string[];
  locks: string[];
  signers: Array<{ role: string; has_key: boolean }>;
  open: boolean;
  state: 'planned' | 'waits' | 'not ready' | 'needs a person' | 'sent back' | 'open';
  why: string;
  /** The state that is signed: a decision counts only for what the person looked at. */
  digest: string;
  reports: GateReport[];
  decision: { by: string; at: string; approved: boolean; waived: Record<string, string>; reason: string } | null;
}

export interface GateBoard {
  /** False in a folder without a specification: the gates are then only a plan. */
  in_force: boolean;
  note: string;
  gates: FlowGate[];
  history: Array<{ at: string; kind: string; good: boolean; text: string }>;
}

export interface GateDecision {
  gate: string;
  role: string;
  passphrase: string;
  state: string;
  approved: boolean;
  waived: Record<string, string>;
  reason: string;
}

export interface OpenChat {
  id: string;
  busy: boolean;
  waiting: number;
  problem: string;
}
