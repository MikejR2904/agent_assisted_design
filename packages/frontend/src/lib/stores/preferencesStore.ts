import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type { Theme } from '@/lib/theme';

export type FileView = 'text' | 'both' | 'preview';

interface PreferencesStore {
  theme: Theme;

  // Editor
  fontSize: number;
  tabSize: number;
  wordWrap: 'on' | 'off';
  minimap: boolean;
  autoSave: boolean;
  autoSaveDelayMs: number;
  /** How a file is opened that can also be shown drawn. */
  fileView: FileView;
  aiInlineCompletion: boolean;
  commitStyle: 'conventional' | 'plain';

  // Layout
  leftWidth: number;
  rightWidth: number;
  leftCollapsed: boolean;
  rightCollapsed: boolean;
  defaultShowTerminal: boolean;

  setTheme: (v: Theme) => void;
  setFontSize: (v: number) => void;
  setTabSize: (v: number) => void;
  setWordWrap: (v: 'on' | 'off') => void;
  setMinimap: (v: boolean) => void;
  setAutoSave: (v: boolean) => void;
  setAutoSaveDelayMs: (v: number) => void;
  setAiInlineCompletion: (v: boolean) => void;
  setFileView: (v: FileView) => void;
  setCommitStyle: (v: 'conventional' | 'plain') => void;
  setLeftWidth: (v: number) => void;
  setRightWidth: (v: number) => void;
  setLeftCollapsed: (v: boolean) => void;
  setRightCollapsed: (v: boolean) => void;
  setDefaultShowTerminal: (v: boolean) => void;
  resetToDefaults: () => void;
}

const DEFAULTS = {
  theme: 'system' as Theme,
  fontSize: 13,
  tabSize: 2,
  wordWrap: 'on' as const,
  minimap: true,
  autoSave: false,
  autoSaveDelayMs: 1500,
  fileView: 'preview' as FileView,
  // It asks the model at every pause in typing, which can cost money.
  aiInlineCompletion: false,
  commitStyle: 'conventional' as const,
  leftWidth: 272,
  rightWidth: 288,
  leftCollapsed: false,
  rightCollapsed: true,
  defaultShowTerminal: false,
};

export const usePreferencesStore = create<PreferencesStore>()(
  persist(
    (set) => ({
      ...DEFAULTS,

      setTheme: (v) => set({ theme: v }),
      setFontSize: (v) => set({ fontSize: v }),
      setTabSize: (v) => set({ tabSize: v }),
      setWordWrap: (v) => set({ wordWrap: v }),
      setMinimap: (v) => set({ minimap: v }),
      setAutoSave: (v) => set({ autoSave: v }),
      setAutoSaveDelayMs: (v) => set({ autoSaveDelayMs: v }),
      setFileView: (v) => set({ fileView: v }),
      setAiInlineCompletion: (v) => set({ aiInlineCompletion: v }),
      setCommitStyle: (v) => set({ commitStyle: v }),
      setLeftWidth: (v) => set({ leftWidth: v }),
      setRightWidth: (v) => set({ rightWidth: v }),
      setLeftCollapsed: (v) => set({ leftCollapsed: v }),
      setRightCollapsed: (v) => set({ rightCollapsed: v }),
      setDefaultShowTerminal: (v) => set({ defaultShowTerminal: v }),
      resetToDefaults: () => set({ ...DEFAULTS }),
    }),
    {
      name: 'preferences-store',
      version: 2,
      // 1: the panels got new widths, and the right one is closed until it is asked for.
      // 2: suggestions while typing use the model of the chats, so they are off until chosen.
      migrate: (kept, version) => ({
        ...(kept as PreferencesStore),
        ...(version < 1 && {
          leftWidth: DEFAULTS.leftWidth,
          rightWidth: DEFAULTS.rightWidth,
          rightCollapsed: DEFAULTS.rightCollapsed,
        }),
        aiInlineCompletion: DEFAULTS.aiInlineCompletion,
      }),
    },
  ),
);
