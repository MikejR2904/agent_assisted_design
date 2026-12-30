'use client';

import { useCallback, useEffect, useState } from 'react';
import { agentChatApi } from '@/lib/agentChat/api';
import type { GateBoard } from '@/lib/agentChat/types';

export interface Gates {
  board: GateBoard | null;
  problem: string;
  refresh: () => void;
  /** Do something that changes the gates and gives their new state. False when it was refused. */
  change: (work: (workspace: string) => Promise<GateBoard>) => Promise<boolean>;
}

/** The gates of a folder. They are worked out from its files, so they are asked for after each change. */
export function useGates(workspace: string | null, version: string): Gates {
  const [held, setHeld] = useState<{ workspace: string; board: GateBoard } | null>(null);
  const [problem, setProblem] = useState('');
  const [again, setAgain] = useState(0);

  useEffect(() => {
    if (workspace === null) return;
    let left = false;
    agentChatApi.gates(workspace)
      .then((board) => { if (!left) { setHeld({ workspace, board }); setProblem(''); } })
      .catch((err: Error) => { if (!left) setProblem(err.message); });
    return () => { left = true; };
  }, [workspace, version, again]);

  // Files also change outside the chat, for example in another program.
  useEffect(() => {
    const look = () => setAgain((count) => count + 1);
    window.addEventListener('focus', look);
    return () => window.removeEventListener('focus', look);
  }, []);

  const change = useCallback(async (work: (workspace: string) => Promise<GateBoard>) => {
    if (workspace === null) return false;
    try {
      setHeld({ workspace, board: await work(workspace) });
      setProblem('');
      return true;
    } catch (err) {
      setProblem((err as Error).message);
      return false;
    }
  }, [workspace]);

  return {
    board: held?.workspace === workspace ? held.board : null,
    problem,
    refresh: useCallback(() => setAgain((count) => count + 1), []),
    change,
  };
}
