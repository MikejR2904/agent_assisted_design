/** Reads the flowcharts of Mermaid, which GitHub and VS Code draw too. Other kinds of diagram are not read. */

export type Shape = 'box' | 'round' | 'store' | 'choice';

export interface DiagramNode {
  id: string;
  text: string;
  shape: Shape;
  /** The box it stands in. */
  group: string | null;
}

export interface DiagramEdge {
  from: string;
  to: string;
  text: string;
  /** An arrow at the start, and at the end. */
  back: boolean;
  forth: boolean;
  dashed: boolean;
}

export interface DiagramGroup {
  id: string;
  text: string;
  group: string | null;
}

export interface Diagram {
  direction: 'TB' | 'BT' | 'LR' | 'RL';
  nodes: DiagramNode[];
  edges: DiagramEdge[];
  groups: DiagramGroup[];
}

const NAME = /^[\p{L}\p{N}_]+(?:[-.][\p{L}\p{N}_]+)*/u;
const SHAPES: Array<[string, string, Shape]> = [
  ['([', '])', 'round'], ['[(', ')]', 'store'], ['((', '))', 'round'], ['[[', ']]', 'box'], ['{{', '}}', 'choice'],
  ['[/', '/]', 'box'], ['(', ')', 'round'], ['[', ']', 'box'], ['{', '}', 'choice'], ['>', ']', 'box'],
];
/** `A -- text --> B` */
const NAMED_LINK = /^(<)?(--|==|-\.)(?![-=.>])\s*(.+?)\s*(-{2,}>|-{3,}|={2,}>|={3,}|\.+->|\.+-)/;
/** `A --> B` and `A -->|text| B` */
const LINK = /^(<)?(-{3,}|-{2,}(?=[>xo])|={3,}|={2,}(?=>)|-\.+-)([>xo])?\s*(?:\|([^|]*)\|)?/;
const LOOKS_ONLY = /^(classDef|class|style|linkStyle|click|direction|accTitle|accDescr)\b/;

export function readDiagram(source: string): Diagram {
  const lines = source.replace(/^\s*---\r?\n[\s\S]*?\r?\n---\r?\n/, '').split(/\r?\n/).map((text, index) => ({ text: text.trim(), at: index + 1 }))
    .filter(({ text }) => text && !text.startsWith('%%'));
  const [first = '', ...others] = statements(lines[0]?.text ?? '');
  const head = /^(?:flowchart|graph)(?:-elk)?(?:\s+(TB|TD|BT|LR|RL))?$/.exec(first);
  if (!head) throw new Error(`Only flowcharts are drawn here. This one begins with "${first}".`);
  lines[0] = { ...lines[0], text: others.join(';') };

  const nodes = new Map<string, DiagramNode>();
  const groups = new Map<string, DiagramGroup>();
  const edges: DiagramEdge[] = [];
  const inside: string[] = [];

  for (const { text: line, at } of lines) {
    for (const statement of statements(line)) {
      if (LOOKS_ONLY.test(statement)) continue;
      if (statement === 'end') {
        if (!inside.pop()) throw new Error(`Line ${at}: "end" closes nothing.`);
        continue;
      }
      const opened = /^subgraph\s*(.*)$/.exec(statement);
      if (opened) {
        const named = /^([^\s["]+)\s*\[(.*)\]$/.exec(opened[1]);
        const id = named?.[1] ?? (plain(opened[1]) || `group ${groups.size + 1}`);
        groups.set(id, { id, text: plain(named?.[2] ?? opened[1]), group: inside.at(-1) ?? null });
        inside.push(id);
        continue;
      }
      chain(statement, at);
    }
  }
  if (inside.length) throw new Error(`The box "${inside.at(-1)}" has no "end".`);
  for (const id of groups.keys()) nodes.delete(id);
  return {
    direction: head[1] === undefined || head[1] === 'TD' ? 'TB' : head[1] as Diagram['direction'],
    nodes: [...nodes.values()], edges, groups: [...groups.values()],
  };

  function chain(statement: string, at: number) {
    let rest = statement;
    let before: string[] = [];
    let link: Omit<DiagramEdge, 'from' | 'to'> | null = null;
    for (;;) {
      const here: string[] = [];
      do {
        rest = rest.replace(/^&/, '').trimStart();
        const [id, left] = node(rest, at);
        here.push(id);
        rest = left.trimStart();
      } while (rest.startsWith('&'));
      if (link) for (const from of before) for (const to of here) edges.push({ from, to, ...link });
      if (!rest) return;
      const named = NAMED_LINK.exec(rest);
      const bare = named ? null : LINK.exec(rest);
      if (!named && !bare) throw new Error(`Line ${at}: "${rest}" is not understood.`);
      const drawn = named ? named[2] : bare![2];
      link = {
        text: plain(named?.[3] ?? bare?.[4] ?? ''),
        back: Boolean((named ?? bare)![1]),
        forth: named ? named[4].endsWith('>') : Boolean(bare![3]),
        dashed: drawn.includes('.'),
      };
      before = here;
      rest = rest.slice((named ?? bare)![0].length).trimStart();
    }
  }

  function node(text: string, at: number): [string, string] {
    const id = NAME.exec(text)?.[0];
    if (!id) throw new Error(`Line ${at}: a block was expected at "${text}".`);
    let rest = text.slice(id.length);
    const found = SHAPES.find(([open]) => rest.startsWith(open));
    let said: Pick<DiagramNode, 'text' | 'shape'> | null = null;
    if (found) {
      const [open, close, shape] = found;
      const quoted = new RegExp(`^\\s*"([^"]*)"\\s*${close.replace(/[[\](){}/]/g, '\\$&')}`).exec(rest.slice(open.length));
      const end = quoted ? 0 : rest.indexOf(close, open.length);
      if (end < 0) throw new Error(`Line ${at}: the block "${id}" is not closed with "${close}".`);
      said = { text: plain(quoted ? quoted[1] : rest.slice(open.length, end)), shape };
      rest = quoted ? rest.slice(open.length + quoted[0].length) : rest.slice(end + close.length);
    }
    rest = rest.replace(/^:::[\w-]+/, '');
    const known = nodes.get(id);
    if (!known) nodes.set(id, { id, text: id, shape: 'box', group: inside.at(-1) ?? null, ...said });
    else if (said) Object.assign(known, said);
    return [id, rest];
  }
}

function statements(line: string): string[] {
  return (line.match(/(?:"[^"]*"|[^;"])+/g) ?? []).map((part) => part.trim()).filter(Boolean);
}

function plain(text: string): string {
  return text.trim().replace(/^"(.*)"$/s, '$1').replace(/^`(.*)`$/s, '$1').replace(/<br\s*\/?>|\\n/gi, '\n').replace(/<[^>]+>/g, '').trim();
}
