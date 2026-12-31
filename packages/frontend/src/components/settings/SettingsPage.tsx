'use client';

import { X } from 'lucide-react';
import { clsx } from 'clsx';
import { IconButton } from '@/components/shell/Shell';
import { ExtensionSettings } from './ExtensionSettings';
import { GeneralSettings } from './GeneralSettings';
import { GitSettings } from './GitSettings';
import { HelperSettings } from './HelperSettings';
import { LearningSettings } from './LearningSettings';
import { MemorySettings } from './MemorySettings';
import { ModelSettings } from './ModelSettings';
import { ScheduleSettings } from './ScheduleSettings';
import { UsageSettings } from './UsageSettings';
import { WorkSettings } from './WorkSettings';

const SECTIONS = {
  general: 'General',
  models: 'Models',
  agents: 'Agents',
  extensions: 'Extensions',
  permissions: 'Permissions',
  memory: 'Memory',
  learning: 'Learning',
  schedules: 'Schedules',
  usage: 'Usage',
  git: 'Git',
} as const;
export type SettingsSection = keyof typeof SECTIONS;

interface SettingsPageProps {
  section: SettingsSection;
  workspace: string;
  onSection: (section: SettingsSection) => void;
  onClose: () => void;
  onClassicAgents: () => void;
  onClassicProviders: () => void;
  onOpenChat: (id: string, title: string) => void;
  /** Put words into the message field of the chat, for the person to send. */
  onAsk: (text: string) => void;
}

/** Everything that can be set, in one place, over the rest of the page. */
export function SettingsPage({ section, workspace, onSection, onClose, onClassicAgents, onClassicProviders, onOpenChat, onAsk }: SettingsPageProps) {
  return (
    <div role="dialog" aria-label="Settings" className="flex h-full min-w-0 flex-1 flex-col bg-surface sm:flex-row" onKeyDown={(e) => { if (e.key === 'Escape') onClose(); }}>
      <nav aria-label="Settings" className="flex flex-shrink-0 gap-1 overflow-x-auto p-3 sm:w-44 sm:flex-col sm:pt-14">
        {(Object.keys(SECTIONS) as SettingsSection[]).map((name) => (
          <button
            key={name}
            onClick={() => onSection(name)}
            aria-current={section === name ? 'page' : undefined}
            className={clsx('whitespace-nowrap rounded-lg px-3 py-1.5 text-left text-sm', section === name ? 'bg-surface-elevated text-gray-100' : 'text-gray-500 hover:bg-surface-raised hover:text-gray-200')}
          >
            {SECTIONS[name]}
          </button>
        ))}
      </nav>
      <div className="relative min-h-0 min-w-0 flex-1 overflow-y-auto">
        <div className="absolute right-3 top-3"><IconButton label="Close the settings" onClick={onClose}><X size={16} /></IconButton></div>
        <div className="mx-auto max-w-3xl px-5 pb-16 pt-4 sm:pt-14">
          {section === 'general' && <GeneralSettings onClassicAgents={onClassicAgents} onClassicProviders={onClassicProviders} />}
          {section === 'models' && <ModelSettings workspace={workspace} />}
          {section === 'agents' && <HelperSettings workspace={workspace} />}
          {section === 'extensions' && <ExtensionSettings workspace={workspace} onAsk={onAsk} onSection={onSection} />}
          {section === 'permissions' && <WorkSettings workspace={workspace} />}
          {section === 'memory' && <MemorySettings workspace={workspace} />}
          {section === 'learning' && <LearningSettings workspace={workspace} />}
          {section === 'schedules' && <ScheduleSettings workspace={workspace} onOpenChat={onOpenChat} />}
          {section === 'usage' && <UsageSettings workspace={workspace} />}
          {section === 'git' && <GitSettings workspace={workspace} />}
        </div>
      </div>
    </div>
  );
}
