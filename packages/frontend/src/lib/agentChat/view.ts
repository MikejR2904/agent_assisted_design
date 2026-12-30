import type { ChatEvent, ChatState, KeptEvent, TimelineItem, Todo } from './types';

export interface ChatView {
  /** The number of the last kept event, to ask for what comes after it. */
  last: number;
  events: KeptEvent[];
  items: TimelineItem[];
  todos: Todo[];
  state: ChatState | null;
  text: string;
  thinking: string;
  output: string;
  held: string;
  /** Goes up whenever files of the project changed. */
  filesVersion: number;
}

export const EMPTY_VIEW: ChatView = {
  last: 0, events: [], items: [], todos: [], state: null,
  text: '', thinking: '', output: '', held: '', filesVersion: 0,
};

const LONGEST_LIVE = 20_000;
const tail = (text: string) => text.slice(-LONGEST_LIVE);

/** Add some events to what the page shows. Events it has seen already are left out. */
export function addEvents(view: ChatView, events: ChatEvent[]): ChatView {
  const next = { ...view };
  let kept: KeptEvent[] | null = null;
  for (const event of events) {
    if (!('seq' in event)) {
      if (event.type === 'state') {
        next.state = event;
        if (!event.busy) next.held = '';
      } else if (event.type === 'text_piece') next.text += event.text;
      else if (event.type === 'text_so_far') next.text = event.text;
      else if (event.type === 'thinking_piece') next.thinking = tail(next.thinking + event.text);
      else if (event.type === 'output_piece') next.output = tail(next.output + event.text);
      else if (event.type === 'held') next.held = event.text;
      continue;
    }
    if (event.seq <= next.last) continue;
    kept ??= [...next.events];
    kept.push(event);
    next.last = event.seq;
    if (event.type === 'turn_start') next.held = '';
    if (event.type === 'text' || event.type === 'tool_start' || event.type === 'turn_end') {
      next.text = '';
      next.thinking = '';
      next.output = '';
    }
    if (event.type === 'tool_end') next.output = '';
    if (event.type === 'tool_end' && event.files.length > 0) next.filesVersion += 1;
    if (event.type === 'rewound' || event.type === 'turn_end') next.filesVersion += 1;
  }
  if (kept) {
    next.events = kept;
    next.items = timeline(kept);
    next.todos = [...kept].reverse().find((e) => e.type === 'todos')?.items ?? [];
  }
  return next;
}

/** The events as a person reads them: a step with its result, a question with its answer. */
export function timeline(events: KeptEvent[]): TimelineItem[] {
  let items: TimelineItem[] = [];
  for (const event of events) {
    const { seq } = event;
    switch (event.type) {
      case 'user':
        items.push({ kind: 'user', seq, at: event.at, text: event.text, how: event.how, copied: event.copied });
        break;
      case 'turn_start':
        // What was said too late for a turn starts another one with the same prompt.
        items = items.map((item) =>
          item.kind === 'user' && item.seq === event.prompt && item.turn === undefined
            ? { ...item, turn: seq } : item);
        break;
      case 'text':
        items.push({ kind: 'text', seq, text: event.text });
        break;
      case 'tool_start':
        items.push({ kind: 'tool', seq, tool: event.tool, arguments: event.arguments });
        break;
      case 'tool_end':
        items = items.map((item) =>
          item.kind === 'tool' && item.seq === event.call ? { ...item, end: event } : item);
        break;
      case 'ask':
        items.push({ kind: 'ask', seq, ask: event });
        break;
      case 'question':
        items.push({ kind: 'question', seq, question: event });
        break;
      case 'answered':
        items = items.map((item) =>
          (item.kind === 'ask' && item.ask.id === event.id)
          || (item.kind === 'question' && item.question.id === event.id)
            ? { ...item, answer: event } : item);
        break;
      case 'notice':
        items.push({ kind: 'notice', seq, text: event.text, level: event.level });
        break;
      case 'turn_end':
        items.push({ kind: 'end', seq, end: event });
        break;
      case 'forked':
        items = items.filter((item) => item.kind !== 'forked');
        items.push({ kind: 'forked', seq, copy: event.copy, removed: event.elsewhere !== undefined });
        break;
      case 'rewound':
        items = event.conversation
          ? items.filter((item) => item.seq < event.to)
          : items.map((item) =>
              item.kind === 'user' && item.seq >= event.to ? { ...item, gone: true } : item);
        items.push({
          kind: 'rewound', seq, files: event.files?.length ?? null, conversation: event.conversation,
        });
        break;
    }
  }
  return items;
}

/** The conversation as Markdown, for the notes of a study or a report. */
export function asMarkdown(items: TimelineItem[]): string {
  const parts = items.flatMap((item) => {
    if (item.kind === 'user') return [`## You\n\n${item.text}`];
    if (item.kind === 'text') return [`## Agent\n\n${item.text}`];
    if (item.kind === 'tool') {
      const files = item.end?.files.map((f) => `${f.path} (+${f.added} -${f.removed})`).join(', ');
      return [`- Step \`${item.tool}\`: ${item.end?.status ?? 'running'}${files ? `, ${files}` : ''}`];
    }
    if (item.kind === 'ask') return [`- Asked to allow \`${item.ask.tool}\` ${item.ask.subject}: ${item.answer?.choice ?? 'open'}`];
    if (item.kind === 'question') return [`- Question: ${item.question.text}\n- Answer: ${item.answer?.text || 'none'}`];
    return [];
  });
  return parts.join('\n\n') + '\n';
}

/** One line that says what a step does. */
export function stepSubject(tool: string, given: Record<string, unknown>): string {
  for (const key of ['command', 'path', 'pattern', 'query', 'url', 'task', 'name', 'objective']) {
    const value = given[key];
    if (typeof value === 'string' && value) return value.split('\n')[0];
  }
  const first = Object.values(given).find((value) => typeof value === 'string' && value);
  return typeof first === 'string' ? first.split('\n')[0] : '';
}
