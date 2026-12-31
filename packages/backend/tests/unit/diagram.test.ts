// The page has no test runner of its own, so the reader of diagrams is tested here.
import { readFileSync } from 'fs';
import path from 'path';
import { describe, expect, it } from 'vitest';
import { layOut, type Box } from '../../../frontend/src/lib/diagram/layout';
import { readDiagram } from '../../../frontend/src/lib/diagram/mermaid';

const apart = (a: Box, b: Box) => a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y;

describe('a flowchart', () => {
  it('is read with its blocks, arrows, words and boxes', () => {
    const found = readDiagram(`%% a note
graph LR; A[Core] -->|asks| B("Queue; two<br/>deep")
  B -. later .-> C{Full?} & D[(Memory)]
  subgraph unit [Matrix unit]
    C <--> E((Array)); A --- E
  end
  C == yes ==> unit
  classDef big fill:#fff`);
    expect(found.direction).toBe('LR');
    expect(found.nodes.map(({ id, text, shape, group }) => [id, text, shape, group])).toEqual([
      ['A', 'Core', 'box', null], ['B', 'Queue; two\ndeep', 'round', null], ['C', 'Full?', 'choice', null],
      ['D', 'Memory', 'store', null], ['E', 'Array', 'round', 'unit'],
    ]);
    expect(found.edges.map(({ from, to, text, back, forth, dashed }) => [from, to, text, back, forth, dashed])).toEqual([
      ['A', 'B', 'asks', false, true, false], ['B', 'C', 'later', false, true, true], ['B', 'D', 'later', false, true, true],
      ['C', 'E', '', true, true, false], ['A', 'E', '', false, false, false], ['C', 'unit', 'yes', false, true, false],
    ]);
    expect(found.groups).toEqual([{ id: 'unit', text: 'Matrix unit', group: null }]);
  });

  it('says in which line something is not understood', () => {
    expect(() => readDiagram('sequenceDiagram\nA->>B: hi')).toThrow('sequenceDiagram');
    expect(() => readDiagram('flowchart TD\nA[one\n')).toThrow('Line 2: the block "A" is not closed');
    expect(() => readDiagram('flowchart TD\nA ?? B')).toThrow('Line 2');
    expect(() => readDiagram('flowchart TD\nsubgraph x\nA')).toThrow('"x" has no "end"');
  });

  it.each(['TB', 'BT', 'LR', 'RL'])('is laid out %s without blocks on top of each other', (direction) => {
    const placed = layOut(readDiagram(`flowchart ${direction}
      A --> B --> C --> A
      A --> D & E & F --> G
      A --> G
      G --> G
      subgraph one
        X --> Y
        subgraph two
          Z
        end
      end
      Y --> Z
      G --> X`));
    placed.nodes.forEach((a, index) => placed.nodes.slice(index + 1).forEach((b) => expect(apart(a, b), `${a.id} and ${b.id}`).toBe(true)));
    const [one, two] = placed.groups;
    for (const node of placed.nodes) {
      expect(apart(node, one), node.id).toBe(!['X', 'Y', 'Z'].includes(node.id));
      expect(apart(node, two), node.id).toBe(node.id !== 'Z');
      expect(node.x >= 0 && node.y >= 0 && node.x + node.width <= placed.width && node.y + node.height <= placed.height).toBe(true);
    }
    expect(placed.edges).toHaveLength(14);
    const [a, g] = ['A', 'G'].map((id) => placed.nodes.find((node) => node.id === id)!);
    const side = placed.across ? 'x' : 'y';
    expect(Math.sign(g[side] - a[side])).toBe(direction === 'TB' || direction === 'LR' ? 1 : -1);
  });

  it('reads the block diagram of the specification', () => {
    const source = readFileSync(path.resolve(__dirname, '../../../../specifications/architectural/block-diagram.mmd'), 'utf-8');
    const placed = layOut(readDiagram(source), { Array: '5 requirements' });
    expect(placed.nodes).toHaveLength(9);
    expect(placed.nodes.find((node) => node.id === 'Scratchpad')?.lines).toEqual(['Scratchpad, two buffers']);
  });
});
