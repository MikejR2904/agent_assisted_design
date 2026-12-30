'use client';

import { useCallback, useEffect, useState } from 'react';
import { settingsApi, type SettingsParts } from '@/lib/agentChat/settings';

export interface Part<Data> {
  data: Data | null;
  problem: string;
  /** Change one thing and look again. False when it was refused, and then ``problem`` says why. */
  change: (what: string, given: object) => Promise<boolean>;
}

/** One part of the settings, for the folder of the open chat. */
export function useSettings<Name extends keyof SettingsParts>(part: Name, workspace: string): Part<SettingsParts[Name]> {
  const [held, setHeld] = useState<{ workspace: string; data: SettingsParts[Name] } | null>(null);
  const [problem, setProblem] = useState('');

  const look = useCallback(
    async () => { setHeld({ workspace, data: await settingsApi.part(part, workspace) }); },
    [part, workspace],
  );
  useEffect(() => {
    let left = false;
    settingsApi.part(part, workspace)
      .then((data) => { if (!left) { setHeld({ workspace, data }); setProblem(''); } })
      .catch((err: Error) => { if (!left) setProblem(err.message); });
    return () => { left = true; };
  }, [part, workspace]);

  const change = useCallback(async (what: string, given: object) => {
    try {
      await settingsApi.change(what, workspace, given);
      await look();
      setProblem('');
      return true;
    } catch (err) {
      setProblem((err as Error).message);
      return false;
    }
  }, [look, workspace]);

  return { data: held?.workspace === workspace ? held.data : null, problem, change };
}
