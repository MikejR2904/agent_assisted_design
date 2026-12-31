'use client';

import { useMemo, useState } from 'react';
import { DiagramView } from '@/components/preview/DiagramView';
import { PLAIN } from '@/components/settings/controls';
import { gateName, limitOf, REPORT_STATES, stateOf, toolList, toolName, valueOf } from '@/lib/agentChat/gates';
import type { GateBoard } from '@/lib/agentChat/types';
import { flowDrawing, reportId } from '@/lib/diagram/maps';
import { Beside, FileLink, Part } from './parts';

/** The way from the specification to the finished layout: which report needs which gate, and the other way round. */
export function FlowMap({ board, onGate, onOpenFile }: { board: GateBoard; onGate: (gate: string) => void; onOpenFile: (path: string) => void }) {
  const [chosen, setChosen] = useState<string | null>(null);
  const drawing = useMemo(() => flowDrawing(board.gates), [board]);
  const gate = board.gates.find((item) => item.id === chosen);
  const report = board.gates.flatMap((item) => item.reports).find((item) => reportId(item.name) === chosen);
  const made = report && !['missing', 'planned'].includes(report.state);
  return (
    <Beside picture={<DiagramView {...drawing} chosen={chosen} onChoose={(id) => setChosen(id === chosen ? null : id)} label="The chip flow" />}>
      {!gate && !report && (
        <>
          <p>A gate opens tools. Each tool writes a report, and a later gate needs that report to be good. When a file a report was made from changes, the report is out of date and the gate shuts again.</p>
          {!board.in_force && <p className="text-gray-500">This is the plan. No gate holds in this folder, because it has no specification.</p>}
        </>
      )}
      {gate && (
        <>
          <div>
            <h2 className="font-serif text-xl text-gray-100">{gateName(gate)}</h2>
            <p className="mt-1">{gate.asks}</p>
          </div>
          <Part title="Now">{stateOf(gate, board.gates)}</Part>
          <Part title="Then opens">{toolList(gate.opens)}</Part>
          <Part title="Signed by">{gate.signers.map((signer) => signer.role.replace(/-/g, ' ')).join(' and ') || 'Nobody. It opens when its reports are good.'}</Part>
          <button onClick={() => onGate(gate.id)} className={PLAIN}>Open the gate</button>
        </>
      )}
      {report && (
        <>
          <div>
            <h2 className="font-serif text-xl text-gray-100">{report.name.replace(/^./, (letter) => letter.toUpperCase())}</h2>
            <p className="mt-1">{REPORT_STATES[report.state]}{report.text && `. ${report.text}`}</p>
          </div>
          <Part title="Made by">{toolName(report.tool)}</Part>
          <Part title="Made from"><ul className="font-mono text-xs">{report.made_from.map((pattern) => <li key={pattern}>{pattern}</li>)}</ul></Part>
          <Part title="Gives">
            <ul className="space-y-1">
              {report.numbers.map((number) => (
                <li key={number.name}>{number.name}: {valueOf(number)} <span className="text-gray-500">({limitOf(number)})</span></li>
              ))}
            </ul>
          </Part>
          <Part title="Report">{made ? <FileLink path={report.file} onOpenFile={onOpenFile} /> : <span className="font-mono text-xs text-gray-500">{report.file}</span>}</Part>
        </>
      )}
    </Beside>
  );
}
