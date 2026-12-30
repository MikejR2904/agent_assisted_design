'use client';

import { useCallback, useEffect, useState } from 'react';
import { agentChatApi } from '@/lib/agentChat/api';
import type { Forks } from '@/lib/agentChat/types';

export interface ForksState {
  forks: Forks | null;
  problem: string;
  refresh: () => void;
  /** Do something that changes the forks and gives their new state. False when it was refused. */
  change: (work: (workspace: string) => Promise<Forks>) => Promise<boolean>;
  /** Ask for something that changes nothing. Undefined when it was refused. */
  look: <Data>(work: (workspace: string) => Promise<Data>) => Promise<Data | undefined>;
}

/** The forks of a folder. ``version`` changes when they have to be asked for again. */
export function useForks(workspace: string | null, version: string, onChange: () => void): ForksState {
  const [held, setHeld] = useState<{ workspace: string; forks: Forks } | null>(null);
  const [problem, setProblem] = useState('');
  const [again, setAgain] = useState(0);

  useEffect(() => {
    if (workspace === null) return;
    let left = false;
    agentChatApi.forks(workspace)
      .then((forks) => { if (!left) { setHeld({ workspace, forks }); setProblem(''); } })
      .catch((err: Error) => { if (!left) setProblem(err.message); });
    return () => { left = true; };
  }, [workspace, version, again]);

  // Results also come in from outside the chat.
  useEffect(() => {
    const look = () => setAgain((count) => count + 1);
    window.addEventListener('focus', look);
    return () => window.removeEventListener('focus', look);
  }, []);

  const look = useCallback(async <Data,>(work: (workspace: string) => Promise<Data>) => {
    if (workspace === null) return undefined;
    try {
      const found = await work(workspace);
      setProblem('');
      return found;
    } catch (err) {
      setProblem((err as Error).message);
      return undefined;
    }
  }, [workspace]);

  const change = useCallback(async (work: (workspace: string) => Promise<Forks>) => {
    const forks = await look(work);
    if (forks === undefined || workspace === null) return false;
    setHeld({ workspace, forks });
    onChange();
    return true;
  }, [look, onChange, workspace]);

  return {
    forks: held?.workspace === workspace ? held.forks : null,
    problem,
    refresh: useCallback(() => setAgain((count) => count + 1), []),
    change,
    look,
  };
}
