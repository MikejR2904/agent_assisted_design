'use client';

import { usePreferencesStore } from '@/lib/stores/preferencesStore';
import type { Theme } from '@/lib/theme';
import { FIELD, Group, NumberField, Page, QUIET, Row, Switch } from './controls';

/** How the page looks and how the editor behaves. Kept in this browser. */
export function GeneralSettings({ onClassicAgents, onClassicProviders }: { onClassicAgents: () => void; onClassicProviders: () => void }) {
  const prefs = usePreferencesStore();
  return (
    <Page title="General" about="How the page looks and how the editor behaves. Kept in this browser.">
      <Group title="Appearance">
        <Row label="Colours">
          <select aria-label="Colours" value={prefs.theme} onChange={(e) => prefs.setTheme(e.target.value as Theme)} className={FIELD}>
            <option value="system">Same as the computer</option>
            <option value="light">Light</option>
            <option value="dark">Dark</option>
          </select>
        </Row>
        <Switch label="Show the terminal when the page opens" on={prefs.defaultShowTerminal} onChange={prefs.setDefaultShowTerminal} />
      </Group>
      <Group title="Editor">
        <Row label="Size of the letters"><NumberField label="Size of the letters" value={prefs.fontSize} min={9} onSave={(value) => prefs.setFontSize(Math.min(24, value ?? 13))} /></Row>
        <Row label="Width of a tab"><NumberField label="Width of a tab" value={prefs.tabSize} min={1} onSave={(value) => prefs.setTabSize(Math.min(8, value ?? 2))} /></Row>
        <Switch label="Wrap long lines" on={prefs.wordWrap === 'on'} onChange={(on) => prefs.setWordWrap(on ? 'on' : 'off')} />
        <Switch label="Small map of the file" on={prefs.minimap} onChange={prefs.setMinimap} />
        <Switch label="Save by itself" on={prefs.autoSave} onChange={prefs.setAutoSave} />
        {prefs.autoSave && <Row label="Milliseconds before it saves"><NumberField label="Milliseconds before it saves" value={prefs.autoSaveDelayMs} min={200} step={100} onSave={(value) => prefs.setAutoSaveDelayMs(value ?? 1500)} /></Row>}
        <Switch label="Suggest code while you type" about="Asks the small model at every pause, which can cost money." on={prefs.aiInlineCompletion} onChange={prefs.setAiInlineCompletion} />
      </Group>
      <Group title="Classic chat" about="The earlier chat has agents and keys of its own.">
        <p className="flex gap-4">
          <button onClick={onClassicAgents} className={QUIET}>Its agents</button>
          <button onClick={onClassicProviders} className={QUIET}>Its model providers</button>
        </p>
      </Group>
      <button onClick={prefs.resetToDefaults} className={QUIET}>Set everything on this page back</button>
    </Page>
  );
}
