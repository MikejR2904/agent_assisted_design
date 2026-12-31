import { currentGate, gateName, REPORT_STATES, stateOf } from '../agentChat/gates';
import type { DesignMap, DesignStage, FlowGate, GateReport } from '../agentChat/types';
import type { Diagram, DiagramEdge, DiagramNode } from './mermaid';

type Tone = 'plain' | 'good' | 'warn' | 'bad' | 'now';

export interface Drawing {
  diagram: Diagram;
  notes: Record<string, string>;
  tones: Record<string, Tone>;
}

const node = (id: string, text: string, shape: DiagramNode['shape'] = 'box'): DiagramNode => ({ id, text, shape, group: null });
const arrow = (from: string, to: string): DiagramEdge => ({ from, to, text: '', back: false, forth: true, dashed: false });

export const reportId = (name: string) => `report ${name}`;

const REPORT_TONES: Partial<Record<GateReport['state'], Tone>> = { good: 'good', limit: 'bad', old: 'warn', touched: 'warn', unfinished: 'warn', unread: 'warn' };

/** Each gate opens tools, each tool writes a report, and the next gates need these reports. */
export function flowDrawing(gates: FlowGate[]): Drawing {
  const now = currentGate(gates);
  const drawing: Drawing = { diagram: { direction: 'TB', nodes: [], edges: [], groups: [] }, notes: {}, tones: {} };
  for (const gate of gates) {
    drawing.diagram.nodes.push(node(gate.id, gateName(gate), 'round'));
    drawing.notes[gate.id] = stateOf(gate, gates);
    drawing.tones[gate.id] = gate.open ? 'good' : gate.state === 'sent back' ? 'warn' : gate === now && gate.state !== 'planned' ? 'now' : 'plain';
    for (const report of gate.reports) {
      const id = reportId(report.name);
      drawing.diagram.nodes.push(node(id, report.name.replace(/^./, (letter) => letter.toUpperCase())));
      drawing.notes[id] = REPORT_STATES[report.state];
      drawing.tones[id] = REPORT_TONES[report.state] ?? 'plain';
      drawing.diagram.edges.push(arrow(id, gate.id));
      for (const opener of gates) if (opener.opens.includes(report.tool)) drawing.diagram.edges.push(arrow(opener.id, id));
    }
  }
  return drawing;
}

export function orderDrawing(stages: DesignStage[], items: DesignMap['items']): Drawing {
  const waits = (stage: DesignStage) => stage.decisions.filter((name) => items[name]?.state === 'open').length;
  return {
    diagram: {
      direction: 'TB', groups: [],
      nodes: stages.map((stage) => node(stage.id, `${stage.id} ${stage.title}`)),
      edges: stages.flatMap((stage) => stage.after.map((earlier) => arrow(earlier, stage.id))),
    },
    notes: Object.fromEntries(stages.map((stage) => [stage.id, waits(stage) ? `${count(waits(stage), 'decision')} open` : count(stage.tests.length, 'test')])),
    tones: Object.fromEntries(stages.filter(waits).map((stage) => [stage.id, 'warn'])),
  };
}

export interface Links {
  /** What it needs, and what needs it, one step away. A test needs the requirements it shows. */
  needs: (id: string) => string[];
  neededBy: (id: string) => string[];
}

export function linksOf(map: DesignMap): Links {
  const needs = new Map<string, string[]>();
  const neededBy = new Map<string, string[]>();
  const join = (id: string, below: string) => {
    if (!map.items[id] || !map.items[below]) return;
    needs.set(id, [...(needs.get(id) ?? []), below]);
    neededBy.set(below, [...(neededBy.get(below) ?? []), id]);
  };
  for (const [id, below] of Object.entries(map.rests_on)) for (const item of below) join(id, item);
  for (const [id, item] of Object.entries(map.items)) for (const test of item.tests ?? []) join(test, id);
  return { needs: (id) => needs.get(id) ?? [], neededBy: (id) => neededBy.get(id) ?? [] };
}

/** Everything that can be reached from an item, the item left out. */
export function reach(from: string, next: (id: string) => string[]): string[] {
  const found = new Set<string>();
  const waiting = [from];
  while (waiting.length) {
    for (const id of next(waiting.pop()!)) {
      if (id !== from && !found.has(id)) {
        found.add(id);
        waiting.push(id);
      }
    }
  }
  return [...found];
}

/** An item in the middle, what it needs on its left, and what needs it on its right. */
export function linksDrawing(map: DesignMap, links: Links, chosen: string, all: boolean): Drawing {
  const left = all ? reach(chosen, links.needs) : links.needs(chosen);
  const right = all ? reach(chosen, links.neededBy) : links.neededBy(chosen);
  const shown = [...new Set([...left, chosen, ...right])];
  const open = shown.filter((id) => map.items[id].state === 'open');
  return {
    diagram: {
      direction: 'LR', groups: [],
      nodes: shown.map((id) => node(id, id, map.items[id].kind === 'test' ? 'round' : map.items[id].kind === 'decision' ? 'choice' : 'box')),
      edges: shown.flatMap((id) => links.needs(id)
        .filter((below) => (all ? shown.includes(below) : id === chosen || below === chosen) && shown.includes(below))
        .map((below) => arrow(below, id))),
    },
    notes: Object.fromEntries(shown.map((id) => [id, short(map.items[id].text)])),
    tones: Object.fromEntries(open.map((id) => [id, 'warn'])),
  };
}

/** What each block of the design has to do, and which open decisions are behind that, however far. */
export function blockNotes(map: DesignMap): Pick<Drawing, 'notes' | 'tones'> & { undecided: Record<string, string[]> } {
  const undecided = Object.fromEntries(map.blocks.map((block) => [block.id, [
    ...new Set(block.requirements.flatMap((name) => reach(name, (id) => map.rests_on[id] ?? []))),
  ].filter((id) => map.items[id]?.kind === 'decision' && map.items[id].state === 'open').sort()]));
  return {
    undecided,
    notes: Object.fromEntries(map.blocks.map(({ id, requirements }) => [
      id, undecided[id].length ? `${count(undecided[id].length, 'decision')} open` : count(requirements.length, 'requirement'),
    ])),
    tones: Object.fromEntries(map.blocks.filter(({ id }) => undecided[id].length).map(({ id }) => [id, 'warn'])),
  };
}

export const count = (number: number, word: string) => `${number} ${word}${number === 1 ? '' : 's'}`;

const short = (text: string) => (text.length > 30 ? `${text.slice(0, 28).trimEnd()}…` : text);
