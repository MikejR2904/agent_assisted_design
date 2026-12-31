import type { Diagram, DiagramEdge, DiagramGroup, DiagramNode } from './mermaid';

export interface Point { x: number; y: number }
export interface Box { x: number; y: number; width: number; height: number }
export interface PlacedNode extends DiagramNode, Box { lines: string[]; note: string }
export interface PlacedGroup extends DiagramGroup, Box {}
export interface PlacedEdge extends DiagramEdge { points: Point[]; label: Point; labelLines: string[] }
export interface Placed { width: number; height: number; nodes: PlacedNode[]; groups: PlacedGroup[]; edges: PlacedEdge[]; across: boolean }

export const LINE = 18;
const LETTER = 7.3;
const LONGEST_LINE = 24;
const GAP = 32;
const RANK_GAP = 48;
const PAD = 16;
const TITLE = 26;
const SWEEPS = 12;

interface Item { id: string; width: number; height: number }
interface Link { from: string; to: string; edge: number }
interface Spot extends Item { rank: number; order: number; x: number; y: number }

/** Gives every block and arrow of a flowchart its place, in rows from the first block to the last. */
export function layOut(diagram: Diagram, notes: Record<string, string> = {}): Placed {
  const across = diagram.direction === 'LR' || diagram.direction === 'RL';
  const turned = diagram.direction === 'BT' || diagram.direction === 'RL';
  const nodes = new Map<string, PlacedNode>(diagram.nodes.map((node) => {
    const lines = wrap(node.text);
    const note = notes[node.id] ?? '';
    const width = Math.max(72, Math.max(...lines.map((line) => line.length), note.length * 0.88) * LETTER + 28);
    return [node.id, { ...node, lines, note, x: 0, y: 0, width, height: (lines.length + (note ? 1 : 0)) * LINE + 20 }];
  }));
  const groups = new Map<string, PlacedGroup>(diagram.groups.map((group) => [group.id, { ...group, x: 0, y: 0, width: 0, height: 0 }]));
  const labels = diagram.edges.map((edge) => (edge.text ? wrap(edge.text) : []));
  const parent = (id: string): string | null => nodes.get(id)?.group ?? groups.get(id)?.group ?? null;
  const known = diagram.edges.map((edge) => [edge.from, edge.to].every((id) => nodes.has(id) || groups.has(id)));
  const routes: Array<Point[] | undefined> = diagram.edges.map(() => undefined);
  const level = (id: string | null): string[] => [...nodes.values(), ...groups.values()].filter((item) => item.group === id).map((item) => item.id);

  /** Where an end of an arrow stands when only the direct content of one box is looked at. */
  const lifted = (id: string, box: string | null): string | null => {
    let now: string | null = id;
    while (now !== null && parent(now) !== box) now = parent(now);
    return now;
  };

  const place = (box: string | null): Item => {
    const items: Item[] = level(box).map((id) => (groups.has(id) ? place(id) : nodes.get(id)!));
    const links: Link[] = diagram.edges.flatMap((edge, index) => {
      if (!known[index]) return [];
      const [from, to] = [lifted(edge.from, box), lifted(edge.to, box)];
      return from !== null && to !== null && from !== to ? [{ from, to, edge: index }] : [];
    });
    const labelRoom = Math.max(0, ...links.map(({ edge }) => (across ? Math.max(0, ...labels[edge].map((l) => l.length)) * LETTER : labels[edge].length * LINE)));
    const size = rows(items.map((item) => (across ? { id: item.id, width: item.height, height: item.width } : item)), links, RANK_GAP + labelRoom);
    const turn = ({ x, y }: Point): Point => {
      const deep = turned ? size.height - y : y;
      return across ? { x: deep, y: x } : { x, y: deep };
    };
    for (const spot of size.spots) {
      const middle = turn({ x: spot.x, y: spot.y });
      const item = nodes.get(spot.id) ?? groups.get(spot.id)!;
      item.x = middle.x - item.width / 2;
      item.y = middle.y - item.height / 2;
    }
    for (const [edge, points] of size.routes) {
      const { from, to } = diagram.edges[edge];
      if (parent(from) === box && parent(to) === box) routes[edge] = points.map(turn);
    }
    const [width, height] = across ? [size.height, size.width] : [size.width, size.height];
    const group = box === null ? null : groups.get(box)!;
    if (!group) return { id: '', width, height };
    group.width = Math.max(width, group.text.length * LETTER) + 2 * PAD;
    group.height = height + 2 * PAD + TITLE;
    return group;
  };
  const whole = place(null);

  // So far each box begins at 0. Now everything gets its place in the whole picture.
  const move = (box: string | null, by: Point) => {
    diagram.edges.forEach((edge, index) => {
      if (known[index] && parent(edge.from) === box && parent(edge.to) === box) routes[index] = routes[index]?.map(({ x, y }) => ({ x: x + by.x, y: y + by.y }));
    });
    for (const id of level(box)) {
      const item = nodes.get(id) ?? groups.get(id)!;
      item.x += by.x;
      item.y += by.y;
      if (groups.has(id)) move(id, { x: item.x + PAD, y: item.y + PAD + TITLE });
    }
  };
  move(null, { x: PAD, y: PAD });

  const edges = diagram.edges.flatMap((edge, index): PlacedEdge[] => {
    if (!known[index]) return [];
    const [from, to] = [edge.from, edge.to].map((id) => nodes.get(id) ?? groups.get(id)!);
    const points = edge.from === edge.to ? loop(from) : routes[index] ?? straight(from, to);
    return [{ ...edge, points, label: halfway(points), labelLines: labels[index] }];
  });
  const right = Math.max(0, ...edges.flatMap((edge) => edge.points.map((point) => point.x + PAD)));
  return {
    width: Math.max(whole.width + 2 * PAD, right), height: whole.height + 2 * PAD,
    nodes: [...nodes.values()], groups: [...groups.values()], edges, across,
  };
}

/** Rows from top to bottom. x and y are the middle of an item. */
function rows(items: Item[], links: Link[], gap: number) {
  const ids = items.map((item) => item.id);
  const after = new Map<string, string[]>(ids.map((id) => [id, []]));
  for (const { from, to } of links) after.get(from)!.push(to);

  // An arrow that closes a circle counts the other way round, so that every circle has a first row.
  const seen = new Map<string, 'open' | 'done'>();
  const backward = new Set<string>();
  const finished: string[] = [];
  const visit = (id: string) => {
    seen.set(id, 'open');
    for (const next of after.get(id)!) {
      if (seen.get(next) === 'open') backward.add(`${id}\n${next}`);
      else if (!seen.has(next)) visit(next);
    }
    seen.set(id, 'done');
    finished.push(id);
  };
  const entered = new Set(links.map((link) => link.to));
  for (const id of [...ids.filter((id) => !entered.has(id)), ...ids]) if (!seen.has(id)) visit(id);
  const forward = links.map((link) => {
    const back = backward.has(`${link.from}\n${link.to}`);
    return back ? { ...link, from: link.to, to: link.from, back } : { ...link, back };
  });

  const rank = new Map<string, number>(ids.map((id) => [id, 0]));
  for (const id of finished.reverse()) {
    for (const link of forward) if (link.from === id) rank.set(link.to, Math.max(rank.get(link.to)!, rank.get(id)! + 1));
  }

  const spots: Spot[] = finished.map((id) => ({ ...items.find((item) => item.id === id)!, rank: rank.get(id)!, order: 0, x: 0, y: 0 }));
  const spot = new Map(spots.map((item) => [item.id, item]));
  const above = new Map<Spot, Spot[]>();
  const below = new Map<Spot, Spot[]>();
  const join = (a: Spot, b: Spot) => {
    below.set(a, [...(below.get(a) ?? []), b]);
    above.set(b, [...(above.get(b) ?? []), a]);
  };
  const ways = forward.map((link) => {
    const way = [spot.get(link.from)!];
    const end = spot.get(link.to)!;
    for (let row = way[0].rank + 1; row < end.rank; row += 1) {
      const bend: Spot = { id: '', width: 10, height: 0, rank: row, order: 0, x: 0, y: 0 };
      spots.push(bend);
      way.push(bend);
    }
    way.push(end);
    way.slice(1).forEach((item, index) => join(way[index], item));
    return { link, way };
  });

  let table: Spot[][] = Array.from({ length: Math.max(0, ...spots.map((item) => item.rank + 1)) }, () => []);
  for (const item of spots) table[item.rank].push(item);
  const number = (all: Spot[][]) => all.forEach((row) => row.forEach((item, index) => { item.order = index; }));
  number(table);
  let best = { table, crossings: crossings(table, below) };
  for (let sweep = 0; sweep < SWEEPS && best.crossings > 0; sweep += 1) {
    const down = sweep % 2 === 0;
    table = table.map((row) => [...row]);
    for (const row of down ? table : [...table].reverse()) {
      const wish = new Map(row.map((item) => {
        const near = (down ? above : below).get(item) ?? [];
        return [item, near.length ? mean(near.map((other) => other.order)) : item.order];
      }));
      row.sort((a, b) => wish.get(a)! - wish.get(b)!);
      row.forEach((item, index) => { item.order = index; });
    }
    const count = crossings(table, below);
    if (count < best.crossings) best = { table, crossings: count };
  }
  table = best.table;
  number(table);

  for (const row of table) {
    let x = 0;
    for (const item of row) {
      item.x = x + item.width / 2;
      x += item.width + GAP;
    }
  }
  for (let sweep = 0; sweep < SWEEPS; sweep += 1) {
    const down = sweep % 2 === 0;
    for (const row of down ? table : [...table].reverse()) {
      settle(row, row.map((item) => {
        const near = (down ? above : below).get(item) ?? [];
        return near.length ? mean(near.map((other) => other.x)) : item.x;
      }));
    }
  }

  let y = 0;
  for (const row of table) {
    const tall = Math.max(...row.map((item) => item.height));
    for (const item of row) item.y = y + tall / 2;
    y += tall + gap;
  }
  const start = spots.length ? Math.min(...spots.map((item) => item.x - item.width / 2)) : 0;
  for (const item of spots) item.x -= start;

  const ends = ports(ways.map(({ way }) => way));
  const routes = new Map<number, Point[]>(ways.map(({ link, way }, index) => {
    const points = way.map((item, at) => {
      if (at === 0) return { x: ends[index].from, y: item.y + item.height / 2 };
      if (at === way.length - 1) return { x: ends[index].to, y: item.y - item.height / 2 };
      return { x: item.x, y: item.y };
    });
    return [link.edge, link.back ? points.reverse() : points];
  }));
  return {
    spots: spots.filter((item) => item.id), routes,
    width: Math.max(0, ...spots.map((item) => item.x + item.width / 2)), height: Math.max(0, y - gap),
  };
}

/** Arrows at the same side of a block stand beside each other, in the order of where they go. */
function ports(ways: Spot[][]): Array<{ from: number; to: number }> {
  const ends = ways.map((way) => ({ from: way[0].x, to: way[way.length - 1].x }));
  const spread = (of: (way: Spot[]) => Spot, next: (way: Spot[]) => Spot, end: 'from' | 'to') => {
    for (const item of new Set(ways.map(of))) {
      const mine = ways.map((way, index) => ({ way, index })).filter(({ way }) => of(way) === item).sort((a, b) => next(a.way).x - next(b.way).x);
      const step = Math.min(28, (item.width * 0.7) / mine.length);
      mine.forEach(({ index }, at) => { ends[index][end] = item.x + (at - (mine.length - 1) / 2) * step; });
    }
  };
  spread((way) => way[0], (way) => way[1], 'from');
  spread((way) => way[way.length - 1], (way) => way[way.length - 2], 'to');
  return ends;
}

/** As near as possible to the wished places, in the same order and without touching. */
function settle(row: Spot[], wishes: number[]) {
  let offset = 0;
  const offsets = row.map((item, index) => {
    if (index > 0) offset += row[index - 1].width / 2 + GAP + item.width / 2;
    return offset;
  });
  const blocks: Array<{ sum: number; count: number }> = [];
  wishes.forEach((wish, index) => {
    blocks.push({ sum: wish - offsets[index], count: 1 });
    while (blocks.length > 1) {
      const [a, b] = blocks.slice(-2);
      if (a.sum / a.count <= b.sum / b.count) break;
      blocks.splice(-2, 2, { sum: a.sum + b.sum, count: a.count + b.count });
    }
  });
  let index = 0;
  for (const { sum, count } of blocks) for (let k = 0; k < count; k += 1, index += 1) row[index].x = sum / count + offsets[index];
}

function crossings(table: Spot[][], below: Map<Spot, Spot[]>): number {
  let count = 0;
  for (const row of table) {
    const ends = row.flatMap((item) => (below.get(item) ?? []).map((other) => [item.order, other.order]));
    for (let a = 0; a < ends.length; a += 1) {
      for (let b = a + 1; b < ends.length; b += 1) {
        if ((ends[a][0] - ends[b][0]) * (ends[a][1] - ends[b][1]) < 0) count += 1;
      }
    }
  }
  return count;
}

function wrap(text: string): string[] {
  return text.split('\n').flatMap((part) => {
    const lines = [''];
    for (const word of part.split(/\s+/)) {
      const now = lines[lines.length - 1];
      if (now && now.length + word.length + 1 > LONGEST_LINE) lines.push(word);
      else lines[lines.length - 1] = now ? `${now} ${word}` : word;
    }
    return lines;
  });
}

const mean = (numbers: number[]) => numbers.reduce((sum, value) => sum + value, 0) / numbers.length;
const middle = (box: Box): Point => ({ x: box.x + box.width / 2, y: box.y + box.height / 2 });

function straight(from: Box, to: Box): Point[] {
  const [a, b] = [middle(from), middle(to)];
  return [border(from, a, b), border(to, b, a)];
}

/** Where the way from the middle of a box towards a point leaves the box. */
function border(box: Box, from: Point, to: Point): Point {
  const [dx, dy] = [to.x - from.x, to.y - from.y];
  if (!dx && !dy) return from;
  const part = Math.min(dx ? box.width / 2 / Math.abs(dx) : Infinity, dy ? box.height / 2 / Math.abs(dy) : Infinity);
  return { x: from.x + dx * part, y: from.y + dy * part };
}

function loop(box: Box): Point[] {
  const right = box.x + box.width;
  return [{ x: right, y: box.y + box.height * 0.3 }, { x: right + 22, y: box.y + box.height / 2 }, { x: right, y: box.y + box.height * 0.7 }];
}

function halfway(points: Point[]): Point {
  if (points.length % 2) return points[(points.length - 1) / 2];
  const [a, b] = points.slice(points.length / 2 - 1);
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
}

/** A smooth line through the points, which leaves and reaches a row at a right angle. */
export function pathOf(points: Point[], across: boolean): string {
  const [first, ...rest] = points;
  let before = first;
  return `M${at(first)}` + rest.map((point) => {
    const [a, b] = across
      ? [{ x: (before.x + point.x) / 2, y: before.y }, { x: (before.x + point.x) / 2, y: point.y }]
      : [{ x: before.x, y: (before.y + point.y) / 2 }, { x: point.x, y: (before.y + point.y) / 2 }];
    before = point;
    return ` C${at(a)} ${at(b)} ${at(point)}`;
  }).join('');
}

const at = ({ x, y }: Point) => `${x.toFixed(1)},${y.toFixed(1)}`;
