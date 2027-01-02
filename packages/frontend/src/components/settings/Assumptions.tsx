import { useState } from 'react';
import type { Assumed, Learning } from '@/lib/agentChat/settings';
import { CARD, FIELD, Group, MAIN, PLAIN, QUIET } from './controls';

type Change = (what: string, given: object) => Promise<boolean>;

const STATE = {
  open: ['not tested', 'text-warning'],
  held: ['holds', 'text-success'],
  broken: ['wrong', 'text-error'],
  accepted: ['accepted untested', 'text-gray-500'],
  dropped: ['dropped', 'text-gray-500'],
} as const;

/** What agents and the specification took for granted. A test or a person settles it. */
export function Assumptions({ assumptions, kinds, change }: { assumptions: Assumed[]; kinds: Learning['kinds']; change: Change }) {
  const open = assumptions.filter((item) => item.status === 'open' || (item.from === 'specification' && item.status === 'broken'));
  const settled = assumptions.filter((item) => !open.includes(item));
  return (
    <Group title="Taken for granted" about="Nobody has shown these yet. When one turns out wrong, what was built on it is marked.">
      {open.length === 0 && <p className="text-sm text-gray-500">Nothing is open.</p>}
      {open.map((item) => <One key={`${item.from}-${item.id}`} item={item} change={change} />)}
      {settled.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm text-gray-500">Settled ({settled.length})</summary>
          <div className="mt-3 space-y-3">{settled.map((item) => <One key={`${item.from}-${item.id}`} item={item} change={change} />)}</div>
        </details>
      )}
      {kinds.rows.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm text-gray-500">Which kinds turn out wrong</summary>
          <table className="mt-2 w-full text-left text-sm text-gray-300">
            <thead className="text-gray-500"><tr><th className="font-normal">Kind</th><th className="font-normal">Here</th><th className="font-normal">Other folders</th><th className="font-normal">Next one wrong</th></tr></thead>
            <tbody>
              {kinds.rows.map((row) => (
                <tr key={row.kind} className="border-t border-surface-overlay">
                  <td className="py-1 pr-3">{row.kind}</td>
                  <td>{row.here[0]} of {row.here[1]}</td>
                  <td>{row.elsewhere[0]} of {row.elsewhere[1]}</td>
                  <td>{Math.round(row.chance * 100)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </Group>
  );
}

function One({ item, change }: { item: Assumed; change: Change }) {
  const [holds, setHolds] = useState<boolean | null>(null);
  const [why, setWhy] = useState('');
  const [by, setBy] = useState('');
  const [working, setWorking] = useState(false);
  const spec = item.from === 'specification';
  const [state, colour] = STATE[item.status];
  const rows = [
    [spec ? 'Weight' : 'Kind', item.kind],
    ['Wrong if', item.wrong_if],
    ['If wrong', item.if_wrong],
    ['Look again', item.look_again],
    ['Rests on it', item.rests_on_it.join(', ')],
    [item.status === 'open' ? 'Before' : 'Shown by', item.why && (item.by ? `${item.why} (${item.by})` : item.why)],
  ];
  const settle = async (given: boolean | null) => {
    setWorking(true);
    const done = await change('assumption', { id: item.id, from: item.from, holds: given, why, by });
    setWorking(false);
    if (done) { setHolds(null); setWhy(''); }
  };
  return (
    <div className={`space-y-2 ${CARD}`}>
      <div className="flex flex-wrap items-baseline gap-x-3">
        <span className="text-gray-100">{item.id}</span>
        <span className="text-gray-500">{spec ? 'specification' : `chat, found by the ${item.found_by}`}</span>
        <span className={`ml-auto ${colour}`}>{state}</span>
      </div>
      <p className="text-gray-200">{item.text}</p>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        {rows.filter(([, text]) => text).map(([name, text]) => (
          <div key={name} className="contents"><dt className="text-gray-500">{name}</dt><dd className="break-words text-gray-300">{text}</dd></div>
        ))}
      </dl>
      {item.status === 'open' && item.chance !== undefined && (
        <p className="text-gray-500">{Math.round(item.chance * 100)}% likely wrong by the record of its kind. About {item.lost} min of work at risk, {item.test} min to test.</p>
      )}
      {holds !== null ? (
        <form onSubmit={(e) => { e.preventDefault(); void settle(holds); }} className="flex flex-wrap items-center gap-2">
          <input autoFocus required value={why} onChange={(e) => setWhy(e.target.value)} aria-label="What shows it" placeholder={holds ? 'What shows that it holds?' : 'What shows that it is wrong?'} className={`min-w-[12rem] flex-1 ${FIELD}`} />
          {spec && <input required value={by} onChange={(e) => setBy(e.target.value)} aria-label="Your name" placeholder="Your name" className={`w-36 ${FIELD}`} />}
          <button disabled={working} className={MAIN}>{holds ? 'It holds' : 'It is wrong'}</button>
          <button type="button" onClick={() => setHolds(null)} className={QUIET}>Cancel</button>
        </form>
      ) : item.status === 'open' || spec ? (
        <div className="flex gap-2">
          {item.status !== 'held' && <button onClick={() => setHolds(true)} className={PLAIN}>It holds</button>}
          {item.status !== 'broken' && <button onClick={() => setHolds(false)} className={PLAIN}>It is wrong</button>}
        </div>
      ) : (
        <button disabled={working} onClick={() => void settle(null)} className={QUIET}>Open it again</button>
      )}
    </div>
  );
}
