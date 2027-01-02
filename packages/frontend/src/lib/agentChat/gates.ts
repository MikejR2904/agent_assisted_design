import type { FlowGate, GateNumber, GateReport } from './types';

export function gateName(gate: FlowGate): string {
  const words = gate.id.replace(/^G\d+[-_]/, '').replace(/[-_]/g, ' ');
  return words === 'rtl' ? 'Verilog' : words.replace(/^./, (letter) => letter.toUpperCase());
}

/** The gate the work is at: the first that is not complete. */
export const currentGate = (gates: FlowGate[]): FlowGate | undefined => gates.find((gate) => !gate.open);

export const goodReports = (gate: FlowGate): number => gate.reports.filter((report) => report.state === 'good').length;

export function stateOf(gate: FlowGate, gates: FlowGate[]): string {
  switch (gate.state) {
    case 'open': return gate.decision ? `Completed by ${gate.decision.by}` : 'Complete';
    case 'needs a person': return 'Waits for your review';
    case 'sent back': return 'Sent back';
    case 'waits': {
      const before = gates[gates.indexOf(gate) - 1];
      return before ? `Waits for ${gateName(before)}` : 'Waits';
    }
    case 'planned': return 'Not started';
    default: return `${goodReports(gate)} of ${gate.reports.length} reports good`;
  }
}

export const REPORT_STATES: Record<GateReport['state'], string> = {
  planned: 'Not made yet',
  good: 'Good',
  limit: 'Misses a limit',
  missing: 'Not made yet',
  old: 'Out of date',
  touched: 'Changed by hand',
  unfinished: 'Did not finish',
  unread: 'A number is missing',
};

const MUST = { '<=': 'at most', '>=': 'at least', '==': 'exactly' };
const UNITS: Record<string, string> = { mm2: 'mm²' };
const withUnit = (value: number | string, unit: string) => `${value}${unit ? ` ${UNITS[unit] ?? unit}` : ''}`;

export const limitOf = ({ must, limit, unit }: GateNumber): string =>
  typeof limit === 'string' ? `${MUST[must]} ${limit}, which the specification does not give yet` : `${MUST[must]} ${withUnit(limit, unit)}`;
export const valueOf = ({ value, unit }: GateNumber): string => (value === null ? 'not measured' : withUnit(value, unit));

/** Numbers of the chip itself, which have a unit: area, slack and power. */
export const chipNumbers = (gates: FlowGate[]): Array<GateNumber & { report: string }> =>
  gates.flatMap((gate) => gate.reports.flatMap((report) =>
    report.numbers.filter((number) => number.unit && number.unit !== 'programs').map((number) => ({ ...number, report: report.name }))));

const plain = (tool: string) => tool.replace(/_/g, ' ');
export const toolList = (tools: string[]): string => tools.map(plain).join(', ');
export const toolName = plain;
