// The page has no test runner of its own, so what it draws and previews is tested here.
import { describe, expect, it } from 'vitest';
import type { DesignMap } from '../../../frontend/src/lib/agentChat/types';
import { layOut } from '../../../frontend/src/lib/diagram/layout';
import { blockNotes, linksDrawing, linksOf, orderDrawing, reach } from '../../../frontend/src/lib/diagram/maps';
import { isNoText, kindOf, linkedFile, readTable } from '../../../frontend/src/lib/preview/files';

const item = (kind: string, more = {}) => ({ kind, text: `${kind} text`, path: 'a.yaml', ...more });
const MAP = {
  here: true, name: 'x', version: '1.0.0', diagrams: [], stages: [],
  blocks: [{ id: 'A', does: '', requirements: ['R2'], files: [], found: [], source: 'x' }, { id: 'B', does: '', requirements: ['R3', 'R3b'], files: [], found: [], source: 'x' }],
  items: { D1: item('decision', { state: 'open' }), v: item('value'), R1: item('requirement'), R2: item('requirement', { tests: ['T1'] }), R3: item('requirement'), R3b: item('requirement'), T1: item('test') },
  rests_on: { v: ['D1'], R1: ['v'], R2: ['R1', 'gone'], R3: [] },
} as unknown as DesignMap;

describe('the map of a design', () => {
  it('finds a decision behind a block, however far it is', () => {
    expect(blockNotes(MAP)).toEqual({ undecided: { A: ['D1'], B: [] }, notes: { A: '1 decision open', B: '2 requirements' }, tones: { A: 'warn' } });
  });

  it('follows a change to everything that needs it, and to the tests that show it', () => {
    const links = linksOf(MAP);
    expect(reach('D1', links.neededBy)).toEqual(['v', 'R1', 'R2', 'T1']);
    expect(links.needs('R2')).toEqual(['R1']);
    const near = linksDrawing(MAP, links, 'R1', false);
    expect(near.diagram.edges.map(({ from, to }) => `${from} ${to}`)).toEqual(['v R1', 'R1 R2']);
    const all = linksDrawing(MAP, links, 'R1', true);
    expect(all.diagram.nodes.map(({ id }) => id)).toEqual(['v', 'D1', 'R1', 'R2', 'T1']);
    const placed = layOut(all.diagram, all.notes).nodes.sort((a, b) => a.x - b.x).map(({ id }) => id);
    expect(placed).toEqual(['D1', 'v', 'R1', 'R2', 'T1']);
  });

  it('marks a stage whose decision is open', () => {
    const stage = (id: string, decisions: string[], after: string[]) => ({ id, title: 'x', result: '', go_on: '', after, tests: ['T1'], decisions });
    const drawn = orderDrawing([stage('M0', ['D1'], []), stage('M1', [], ['M0'])], MAP.items);
    expect(drawn.notes).toEqual({ M0: '1 decision open', M1: '1 test' });
    expect(drawn.diagram.edges).toMatchObject([{ from: 'M0', to: 'M1' }]);
  });
});

describe('the preview of a file', () => {
  it('knows what can be drawn and what is no text', () => {
    expect(['a.MD', 'a.csv', 'a.mmd', 'a.svg', 'a.pdf', 'a.sv'].map(kindOf)).toEqual(['markdown', 'table', 'diagram', 'picture', 'pdf', null]);
    expect(['a.png', 'a.svg'].map(isNoText)).toEqual([true, false]);
  });

  it('follows a link in a document only inside the folder', () => {
    expect(linkedFile('docs\\guide.md', '../rtl/a%20b.sv#L3')).toBe('rtl/a b.sv');
    expect(linkedFile('docs/guide.md', '/README.md')).toBe('README.md');
    for (const link of ['../../x', 'https://a.b/c', '//a.b/c', 'javascript:alert(1)', '#part', 'file:///c', '%zz']) expect(linkedFile('docs/guide.md', link), link).toBeNull();
  });

  it('reads a table with quotes, separators and line breaks in its fields', () => {
    expect(readTable('a,b\r\n"1, ""x""\ny",2\r\n\r\n3,', ',')).toEqual([['a', 'b'], ['1, "x"\ny', '2'], ['3', '']]);
  });
});
