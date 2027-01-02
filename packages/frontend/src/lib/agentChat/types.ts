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
  /** It happened in a fork whose files are removed. */
  elsewhere?: string;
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
  | { type: 'forked'; chat: string; turn?: number | null; copy?: string }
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
  | { kind: 'forked'; seq: number; copy?: string; removed?: boolean }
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
  /** Patterns of the files it is made from. */
  made_from: string[];
  /** Whether the agent of a chat can run this tool. */
  in_chat: boolean;
  /** Programs it needs that are not installed on this computer. */
  not_here: string[];
  state: 'planned' | 'good' | 'limit' | 'missing' | 'old' | 'touched' | 'unfinished' | 'unread';
  text: string;
  /** Set when it was made with a change, or rests on an assumption, that was shown to be wrong. */
  doubt: string;
  numbers: GateNumber[];
}

export interface FlowGate {
  id: string;
  title: string;
  asks: string;
  opens: string[];
  locks: string[];
  signers: Array<{ role: string; has_key: boolean }>;
  /** Complete: a person signed exactly this state. */
  open: boolean;
  /** The tools it opens may run, which can be before it is complete. */
  lets_run: boolean;
  /** What whoever signs has to answer in writing, with files that help to. */
  review: Array<{ id: string; asks: string; look: string[] }>;
  /** What changed since it was last approved. Null when nobody has. */
  since: { at: string; files: string[] } | null;
  state: 'planned' | 'waits' | 'not ready' | 'needs a person' | 'sent back' | 'open';
  why: string;
  /** The state that is signed: a decision counts only for what the person looked at. */
  digest: string;
  reports: GateReport[];
  decision: { by: string; at: string; approved: boolean; waived: Record<string, string>; reason: string; review: Record<string, { asks: string; answer: string }> } | null;
}

export interface GateBoard {
  /** False in a folder without a specification: the gates are then only a plan. */
  in_force: boolean;
  note: string;
  gates: FlowGate[];
  history: Array<{ at: string; kind: string; good: boolean; text: string }>;
  jobs: Job[];
  /** What was taken for granted and not shown, and what the specification has that is wrong. */
  assumed: Array<{ id: string; text: string; status: 'open' | 'broken' }>;
  /** What to do now and who does it. None in a plan and when every gate is complete. */
  next: { gate: string; works_on: string; skill: string; steps: Array<{ who: 'agent' | 'person' | 'nobody'; text: string }> } | null;
}

/** Work that was packed for another computer and waits for its result. */
export interface Job {
  id: string;
  tool: string;
  evidence: string;
  at: string;
  /** False once a file it was made from changed. */
  fits: boolean;
}

export interface GateDecision {
  gate: string;
  role: string;
  passphrase: string;
  state: string;
  approved: boolean;
  waived: Record<string, string>;
  reason: string;
  answers: Record<string, string>;
}

export interface OpenChat {
  id: string;
  busy: boolean;
  waiting: number;
  problem: string;
}

export interface ForkChat {
  id: string;
  title: string;
  at: string;
  last: string;
  parent: string | null;
  /** The whole chat was copied, not only what came before a message. */
  whole: boolean;
  /** The fork whose files it works on. Null for those of the folder. */
  copy: string | null;
  had_files: string | null;
  messages: number;
}

export interface ForkNumber extends GateNumber {
  report: string;
  gate: string;
  state: GateReport['state'];
}

export interface ForkFolder {
  /** Null for the folder itself. */
  copy: string | null;
  chat: string | null;
  at: string | null;
  branch: string | null;
  /** Files that are not as in the folder itself. */
  changed: string[] | null;
  in_force: boolean;
  gates: [number, number];
  reports: [number, number];
  numbers: ForkNumber[];
  usd: string;
  unpriced: number;
  turns: number;
  seconds: number;
}

export interface Forks {
  here: string | null;
  chats: ForkChat[];
  folders: ForkFolder[];
  removed: Array<{ id: string; at: string; files: number }>;
  choices: Array<{ kind: 'kept' | 'taken back' | 'removed'; copy: string; reason: string | null; at: string; files: number }>;
  can_take_back: boolean;
}

/** What keeping a fork would do. ``lost`` are files that only the folder has, or has newer. */
export interface KeepPlan {
  write: string[];
  delete: string[];
  lost: string[];
  digest: string;
}

export interface TraceStep {
  chat: string;
  title: string;
  seq: number;
  tool: string;
  at: string;
  asked: string;
  said: string;
  allowed: string | null;
  record: StepRecord;
}

/** Whether the chat shows a step as the signed record has it. ``unlinked`` is one from before both were linked. */
export interface StepRecord {
  state: 'same' | 'differs' | 'broken' | 'missing' | 'unlinked';
  run: string | null;
  apart: string[];
}

export interface EvidenceRun {
  run: string;
  /** ``hidden`` is in the signed record and not in the chat. ``open`` has no end on record. */
  state: 'same' | 'differs' | 'broken' | 'missing' | 'hidden' | 'open';
  at: string;
  steps: number;
  problems: string[];
  apart: string[];
  seq: number | null;
  asked: string;
}

export interface Evidence {
  chat: string;
  state: 'same' | 'differs' | 'broken' | 'missing' | 'hidden' | 'empty';
  runs: EvidenceRun[];
  /** Events that were said in the chat this one was forked from, and are checked there. */
  copied: number;
  decisions: Array<{ at: string; by: string; person: boolean; yes: boolean; what: string; about: string; seq: number | null; signed: boolean }>;
  folder: {
    logs: Array<{ id: string; name: string; records: number; older: number; problems: string[] }>;
    gone: string[];
  };
  assurance: { level: string | null; store: string; cannot_catch: string[] };
}

/** One event as it was recorded, from either of the two chains of a run or from a log of the folder. */
export interface LogEvent {
  chain: string;
  n: number;
  at: string;
  type: string;
  hash: string;
  payload: string;
}

export interface LogCall {
  tool: string;
  at: string;
  /** Without the time it waited for an answer. */
  ms: number | null;
  waited: number | null;
  arguments: Record<string, unknown>;
  status: string;
  output: string;
  error: string;
  decisions: Array<{ at: string; answer: string; by: string; authority: string }>;
  files: Array<{ path: string; digest: string }>;
}

export interface LogTurn {
  turn: number;
  at: string;
  ms: number | null;
  model: string;
  usage: Record<string, unknown>;
  /** Characters of reasoning that the model reported. The text is not shown. */
  reasoning: number;
  request: boolean;
  failed: string[];
  said: string;
  calls: LogCall[];
}

export interface RunLog {
  run: string;
  asked: string;
  at: string;
  ended: string | null;
  status: string;
  reason: string;
  turns: LogTurn[];
  events: LogEvent[];
}

interface Change {
  path: string;
  by: Origin;
  how: FileChange['how'];
  added: number;
  removed: number;
  diff: string;
  /** Whether both versions were kept. */
  held: boolean;
}

export interface Why {
  can: boolean;
  text: string;
  good_at?: string;
  bad_at?: string;
  from?: number;
  to?: number;
  guesses: Array<Change & { why: string }>;
  /** What runs on this computer. Empty when it is only a check. */
  asks?: string;
  not_here?: string[];
  job?: string | null;
  running: boolean;
  runs: number;
  failed: string | null;
  found: {
    id: string;
    at: string;
    verdict: 'proven' | 'not repeated' | 'not in these files' | 'stopped';
    /** Each set repairs the number alone. */
    sets: string[][];
    /** Whether these changes alone make it fail. */
    enough: boolean | null;
    runs: Array<{ back: string[]; value: number | null; good: boolean | null; text: string; version?: string | null }>;
    where: string | null;
    files: Array<Change & { checks: boolean }>;
    reached: {
      repaired: string | null;
      still: boolean;
      reports: Array<{ report: string; at: string; passed: boolean; now: boolean }>;
      decisions: Array<{ gate: string; by: string; at: string }>;
      forks: string[];
      lessons: string[];
      chats: Array<{ chat: string; files: string[] }>;
    } | null;
    draft: LessonText | null;
    lesson: { id: string; status: string } | null;
  } | null;
}

export type LessonText = Record<'cause' | 'signs' | 'do' | 'limits', string>;

export type Origin = TraceStep | { editor: true; at: string } | null;

export interface Trace {
  gate: string;
  report: string;
  number: string;
  file: string;
  tool: string;
  value: number | null;
  unit: string;
  must: GateNumber['must'];
  limit: number | null;
  source: string;
  problem: string;
  made: { at: string; step: TraceStep | null; where: string | null; tools: Record<string, string> | null; from_fork: string | null } | null;
  files: Array<{ path: string; digest: string; same: boolean; by: Origin }>;
  behind: Array<{ id: string; kind: string; text: string }>;
  note: string;
  history: Array<{ at: string; value: number | null; good: boolean | null; changed: string[] }>;
  turned: { from: number; to: number; at: string; files: Array<{ path: string; by: Origin }> } | null;
  decision: { by: string; at: string; approved: boolean; reason: string; waived: Record<string, string>; about_this: boolean } | null;
}

export interface Found {
  id: string;
  title: string;
  at: string;
  workspace: string;
  places: Array<{ seq: number; who: 'you' | 'agent'; text: string }>;
}

/** The design as its specification describes it (tools/flow_agent/design_map.py). */
export interface DesignMap {
  here: true;
  name: string;
  version: string;
  diagrams: Array<{ path: string; title: string; text: string }>;
  blocks: DesignBlock[];
  items: Record<string, DesignItem>;
  /** For every item, the items it needs. */
  rests_on: Record<string, string[]>;
  stages: DesignStage[];
}

export interface DesignBlock {
  /** Its name in the diagram. */
  id: string;
  does: string;
  requirements: string[];
  files: string[];
  found: string[];
  source: string;
}

export interface DesignItem {
  kind: 'value' | 'requirement' | 'decision' | 'assumption' | 'test';
  text: string;
  more?: string;
  source?: string;
  state?: string;
  stage?: string;
  tests?: string[];
  path: string;
}

export interface DesignStage {
  id: string;
  title: string;
  result: string;
  go_on: string;
  after: string[];
  tests: string[];
  decisions: string[];
}
