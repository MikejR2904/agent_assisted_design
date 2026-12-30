'use client';

import { useEffect, useState } from 'react';
import { usePreferencesStore } from '@/lib/stores/preferencesStore';

export type Theme = 'system' | 'light' | 'dark';

const DARK = '(prefers-color-scheme: dark)';

/** Whether the page is dark now. */
export function useDark(): boolean {
  const theme = usePreferencesStore((state) => state.theme);
  const [system, setSystem] = useState(false);
  useEffect(() => {
    const query = matchMedia(DARK);
    const look = () => setSystem(query.matches);
    look();
    query.addEventListener('change', look);
    return () => query.removeEventListener('change', look);
  }, []);
  return theme === 'dark' || (theme === 'system' && system);
}
