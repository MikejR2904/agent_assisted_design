// The page has no test runner of its own, so the reader of wave files is tested here.
import { describe, expect, it } from 'vitest';
import { indexAt, readVcd, segments, shown } from '../../../frontend/src/lib/wave/vcd';

const HEAD = `$date today $end $timescale 1ns $end $scope module tb $end $var wire 1 ! clk $end
$scope module dut $end $var reg 8 " count [7:0] $end $var wire 1 ! clk $end $upscope $end
$var real 64 # v $end $upscope $end $enddefinitions $end
`;

describe('a value change dump', () => {
  it('gives each signal its changes, with the digits that were left out', () => {
    const waves = readVcd(`${HEAD}#0 $dumpvars 0! bx " r0.5 # $end\n#5 1!\nb101 "\n#10 0!\n#15 1! b11111111 "\n#20\n`);
    expect(waves.signals.map((signal) => signal.path)).toEqual(['tb.clk', 'tb.dut.count[7:0]', 'tb.dut.clk', 'tb.v']);
    expect([waves.end, waves.timescale, waves.cut]).toEqual([20, '1ns', false]);
    const count = waves.signals[1];
    expect(count.times).toEqual([0, 5, 15]);
    expect([0, 1, 2].map((index) => shown(count, index, 'hex'))).toEqual(['xx', '05', 'ff']);
    expect(shown(count, 2, 'decimal')).toBe('255');
    expect([indexAt(count, 14), indexAt(count, -1)]).toEqual([1, -1]);
    expect(shown(waves.signals[3], 0, 'hex')).toBe('0.5');
    expect(() => readVcd('module a;')).toThrow('$enddefinitions');
  });

  it('is drawn with few pieces, however many changes there are', () => {
    const text = Array.from({ length: 100_000 }, (_, index) => `#${index * 5}\n${index % 2}!\n`).join('');
    const clock = readVcd(HEAD + text).signals[0];
    const whole = segments(clock, 0, 500_000, 800);
    expect(whole.length).toBeLessThan(5);
    expect(whole[0]).toMatchObject({ x1: 0, busy: true });
    const near = segments(clock, 100, 200, 800);
    expect(near.map((piece) => piece.busy)).toEqual(Array(near.length).fill(false));
    expect(near.length).toBe(21);
    near.slice(1).forEach((piece, index) => expect(piece.x1).toBeCloseTo(near[index].x2));
  });
});
