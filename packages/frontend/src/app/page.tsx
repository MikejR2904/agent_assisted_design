'use client';

import { useCallback, useEffect, useState } from 'react';
import {
  RefreshCw, X, Lock, PanelLeft, PanelRight, Plus, Search, SquareTerminal,
} from 'lucide-react';
import dynamic from 'next/dynamic';
import { GateStepper } from '@/components/panels/GateStepper';
import { TelemetryPanel } from '@/components/panels/TelemetryPanel';
const TerminalPanel = dynamic(
  () => import('@/components/panels/TerminalPanel').then((mod) => mod.TerminalPanel),
  { ssr: false }
);
import { AgentSummaryPanel } from '@/components/panels/AgentSummaryPanel';
import { ChatArea } from '@/components/chat/ChatArea';
import { AgentChatPanel } from '@/components/agent/AgentChatPanel';
import { ChatFacts } from '@/components/agent/ChatFacts';
import { ChangesPanel } from '@/components/agent/ChangesPanel';
import { FlowGates } from '@/components/agent/FlowGates';
import { EvidencePanel } from '@/components/agent/EvidencePanel';
import { ForksPanel } from '@/components/agent/ForksPanel';
import { GatesPanel } from '@/components/agent/GatesPanel';
import { StartHere } from '@/components/agent/StartHere';
import { TraceDrawer, type Asked } from '@/components/agent/TraceDrawer';
import { ChatSearch } from '@/components/ChatSearch';
import { Waveform } from '@/components/wave/Waveform';
import { useAgentChat } from '@/hooks/useAgentChat';
import { useForks } from '@/hooks/useForks';
import { useGates } from '@/hooks/useGates';
import { agentChatApi } from '@/lib/agentChat/api';
import { useOpenChats } from '@/lib/stores/openChatsStore';
import { useProjectStore } from '@/lib/stores/projectStore';
import { baseOf, forkOf, inFork, REPOSITORY, useWorkspace, workspaceOf } from '@/lib/workspace';
import toast from 'react-hot-toast';
import { FileExplorer } from '@/components/sidebar/FileExplorer';
import { GitPanel } from '@/components/sidebar/GitPanel';
import { ProjectSidebar } from '@/components/sidebar/ProjectSidebar';
import { AgentList } from '@/components/sidebar/AgentList';
import { AgentManager } from '@/components/AgentManager';
import { ProviderManager } from '@/components/ProviderManager';
import { FileView } from '@/components/preview/FileView';
import { MapPanel } from '@/components/map/MapPanel';
import { isNoText } from '@/lib/preview/files';
import { FileSearchModal } from '@/components/FileSearchModal';
import { CommandPaletteModal } from '@/components/CommandPaletteModal';
import { StatusBar } from '@/components/StatusBar';
import { SettingsPage, type SettingsSection } from '@/components/settings/SettingsPage';
import { Drawer, IconButton, Nailong, Tabs } from '@/components/shell/Shell';
import { SideMenu } from '@/components/shell/SideMenu';
import { useDark } from '@/lib/theme';
import { useAgentStore } from '@/lib/stores/agentStore';
import { useConfigStore } from '@/lib/stores/configStore';
import { useSessionStore } from '@/lib/stores/sessionStore';
import { useTelemetryStore } from '@/lib/stores/telemetryStore';
import { usePreferencesStore } from '@/lib/stores/preferencesStore';
import { filesApi } from '@/lib/api/client';
import type { ExperimentalCondition } from '@agent_design/shared/types';
import { EXPERIMENTAL_CONDITIONS } from '@agent_design/shared/constants';
import { clsx } from 'clsx';

// Layout tab type
type CenterTab = 'chat' | 'gates' | 'map' | 'forks' | 'changes' | 'evidence' | 'editor' | 'classic';
type SidebarTab = 'files' | 'agents' | 'projects' | 'git';
type RightTab = 'telemetry' | 'memory';

interface OpenFile {
  /** Folder and path: two folders can hold a file with the same path. */
  id: string;
  workspace: string;
  path: string;
  content: string;
  locked: boolean;
}

// Condition selector
const CONDITIONS = Object.values(EXPERIMENTAL_CONDITIONS);

const CHATS_EVERY_MS = 4000;
const MIN_PANEL_WIDTH = 220;
const MAX_PANEL_WIDTH = 480;

function pathSegments(p: string): string[] {
  return p.split(/[/\\]/).filter(Boolean);
}

export default function NailongPage() {
  const [centerTab, setCenterTab] = useState<CenterTab>('chat');
  const [sidebarTab, setSidebarTab] = useState<SidebarTab>('projects');
  const [rightTab, setRightTab] = useState<RightTab>('telemetry');
  const [showAgentManager, setShowAgentManager] = useState(false);
  const [showProviderManager, setShowProviderManager] = useState(false);
  const [settings, setSettings] = useState<SettingsSection | null>(null);
  const [showFileSearch, setShowFileSearch] = useState(false);
  const [showCommandPalette, setShowCommandPalette] = useState(false);
  const [openFiles, setOpenFiles] = useState<OpenFile[]>([]);
  const [activeByWorkspace, setActiveByWorkspace] = useState<Record<string, string | null>>({});
  const [dirtyByPath, setDirtyByPath] = useState<Record<string, boolean>>({});
  const [eolByPath, setEolByPath] = useState<Record<string, 'LF' | 'CRLF'>>({});
  const [loadingFile, setLoadingFile] = useState(false);
  const [showTerminal, setShowTerminal] = useState(false);
  const [terminalSize, setTerminalSize] = useState<{ width: number; height: number } | null>(null);

  const { fetchAgents } = useAgentStore();
  const { setCondition, sessionId } = useConfigStore();
  const { getActiveSession, activeCondition, createSession, renameSession, openFork, openSaved, switchSession, leaveForks, sessions } = useSessionStore();
  const session = getActiveSession();
  const workspace = useWorkspace();
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const { setCondition: setTelemetryCondition } = useTelemetryStore();
  const {
    leftWidth, setLeftWidth, rightWidth, setRightWidth,
    leftCollapsed, setLeftCollapsed, rightCollapsed, setRightCollapsed,
    defaultShowTerminal,
  } = usePreferencesStore();

  const [isMounted, setIsMounted] = useState(false);
  const isAnyFileDirty = Object.values(dirtyByPath).some(Boolean);
  const chat = useAgentChat(isMounted ? session : null);
  const done = `${chat.view.filesVersion}-${chat.view.state?.busy ?? false}`;
  const gates = useGates(isMounted ? workspace : null, `${done}-${settings !== null}`);
  // Goes up when a choice between forks changed the files.
  const [outside, setOutside] = useState(0);
  const { refresh: lookAtGates } = gates;
  const forks = useForks(isMounted ? workspace : null, `${done}-${session?.id}-${centerTab === 'forks'}`, useCallback(() => {
    setOutside((count) => count + 1);
    lookAtGates();
  }, [lookAtGates]));
  const hasForks = (forks.forks?.chats.length ?? 0) > 0;
  const removed = forks.forks?.removed;
  useEffect(() => { if (removed?.length) leaveForks(removed.map((fork) => fork.id)); }, [removed, leaveForks]);
  const [asked, setAsked] = useState<Asked | null>(null);
  const [showChatSearch, setShowChatSearch] = useState(false);
  const [shownGate, setShownGate] = useState<string | null>(null);
  useEffect(() => { setShownGate(null); }, [workspace]);
  // Choosing a chat, or a tab of one, leads back from the settings.
  useEffect(() => { setSettings(null); }, [session?.id, centerTab]);
  const { chats: openChats, refresh: refreshChats } = useOpenChats();
  const { fetchProjects, projects } = useProjectStore();

  const shownFiles = openFiles.filter((f) => f.workspace === workspace);
  const activeId = activeByWorkspace[workspace] ?? null;
  const activeFilePath = shownFiles.find((f) => f.id === activeId)?.path ?? null;
  const setActiveId = (id: string | null) => setActiveByWorkspace((prev) => ({ ...prev, [workspace]: id }));

  const dark = useDark();
  useEffect(() => {
    if (isMounted) document.documentElement.classList.toggle('dark', dark);
  }, [dark, isMounted]);

  // Which other chats work or wait. The title says it when this page is not in front.
  useEffect(() => {
    void fetchProjects();
    void refreshChats();
    const timer = setInterval(() => { void refreshChats(); }, CHATS_EVERY_MS);
    return () => clearInterval(timer);
  }, [fetchProjects, refreshChats]);
  const waitingChats = Object.values(openChats).filter((item) => item.waiting > 0).length;
  useEffect(() => {
    document.title = waitingChats > 0 ? `(${waitingChats}) needs you · Nailong` : 'Nailong';
  }, [waitingChats]);

  // Hydrate agents on mount; seed terminal visibility from the persisted preference.
  // Deliberately runs once on mount only (fetchAgents is a stable store action) — re-adding
  // defaultShowTerminal to the deps would re-open/close the terminal on every preference
  // change, not just on load.
  useEffect(() => {
    void fetchAgents();
    setIsMounted(true);
    setShowTerminal(defaultShowTerminal);
  }, [fetchAgents]);

  // Warn on tab close/refresh with unsaved editor changes.
  useEffect(() => {
    if (!isAnyFileDirty) return;
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', handler);
    return () => window.removeEventListener('beforeunload', handler);
  }, [isAnyFileDirty]);

  // Ctrl/Cmd+P — fuzzy file search; with Shift, P is the command palette and F searches all chats
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.shiftKey && e.key.toLowerCase() === 'f') {
        e.preventDefault();
        setShowChatSearch(true);
      }
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'p') {
        e.preventDefault();
        if (e.shiftKey) {
          setShowCommandPalette(true);
        } else {
          setShowFileSearch(true);
        }
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);

  // Handlers

  const handleSelectCondition = (c: ExperimentalCondition) => {
    setCondition(c);
    setTelemetryCondition(c);
  };

  const handleSend = async (text: string, how: 'steer' | 'queue' = 'steer') => {
    const target = session ?? createSession({ workspace });
    setCenterTab('chat');
    try {
      await agentChatApi.open(target.id, workspaceOf(target), target.condition);
      await agentChatApi.send(target.id, text, how);
    } catch (err) {
      toast.error((err as Error).message);
      setDrafts((prev) => ({ ...prev, [target.id]: prev[target.id] || text }));
      return;
    }
    // A message can also come from a button or the review, and then the draft stays.
    setDrafts((prev) => {
      const draft = (prev[draftKey] ?? '').trim();
      return draft && text.startsWith(draft) ? { ...prev, [draftKey]: '' } : prev;
    });
    if (target.title === 'New session') renameSession(target.id, text.split('\n')[0].slice(0, 60));
  };

  const handleFork = async (ownFiles: boolean, before?: { turn: number; text: string }) => {
    if (!session) return;
    try {
      const { id, copy } = await agentChatApi.fork(session.id, before?.turn, ownFiles);
      if (before) setDrafts((prev) => ({ ...prev, [id]: before.text }));
      openFork(session, id, copy ? inFork(workspace, copy) : workspace);
    } catch (err) {
      toast.error((err as Error).message);
    }
  };

  /** Show a chat, also one that this browser does not list yet. */
  const openChat = (id: string, title: string, where: string) => {
    if (sessions.some((item) => item.id === id)) switchSession(id);
    else openSaved(id, title, where);
    setCenterTab('chat');
    setSettings(null);
    setAsked(null);
  };

  /** A step of a chat, which can be one of the folder or of a fork of it. */
  const openChatOfFork = (id: string, title: string) => {
    const known = forks.forks?.chats.find((item) => item.id === id);
    openChat(id, title, inFork(workspace, known ? known.copy : forkOf(workspace)));
  };

  /** A file of the folder that is asked about. The editor shows the folder of the open chat. */
  const openFileOf = (where: string, path: string) => {
    if (where !== workspace) {
      const chatThere = forks.forks?.chats.find((item) => item.copy === forkOf(where));
      if (chatThere) openChat(chatThere.id, chatThere.title, where);
    }
    setAsked(null);
    void handleFileSelect(path, where);
  };

  const folderName = (where: string) => {
    const base = baseOf(where);
    const project = projects.find((item) => `project:${item.id}` === base);
    const name = base === REPOSITORY ? 'The chip design' : project?.name ?? CONDITIONS.find((c) => c.id === base)?.label ?? base;
    return forkOf(where) ? `${name}, fork` : name;
  };
  const everywhere = [REPOSITORY, ...CONDITIONS.map((c) => c.id as string), ...projects.map((item) => `project:${item.id}`)];

  const handleFileSelect = async (chosen: string, where = workspace) => {
    // The file list of Windows and a link in a document write the same path differently.
    const path = chosen.replace(/\\/g, '/');
    const id = `${where}|${path}`;
    const setActiveId = (open: string) => setActiveByWorkspace((prev) => ({ ...prev, [where]: open }));
    setCenterTab('editor');
    const alreadyOpen = openFiles.some((f) => f.id === id);
    if (alreadyOpen) {
      setActiveId(id);
      return;
    }
    setLoadingFile(true);
    try {
      // Determine if it's a config file (locked) or workspace file
      let entry: OpenFile;
      if (path === 'architecture.toml' || path === 'gates.json') {
        const result = await filesApi.readConfig(path);
        entry = { id, workspace: where, path, content: result.content, locked: result.locked };
      } else if (isNoText(path)) {
        entry = { id, workspace: where, path, content: '', locked: true };
      } else {
        const result = await filesApi.read(path, where);
        entry = { id, workspace: where, path, content: result.content, locked: false };
      }
      setOpenFiles((prev) => [...prev, entry]);
      setActiveId(id);
    } catch (err) {
      toast.error(`${path}: ${(err as Error).message}`);
    } finally {
      setLoadingFile(false);
    }
  };

  const handleCloseTab = (id: string) => {
    if (dirtyByPath[id] && !window.confirm('You have unsaved changes in this file. Discard them and close the tab?')) {
      return;
    }
    const remaining = shownFiles.filter((f) => f.id !== id);
    setOpenFiles(openFiles.filter((f) => f.id !== id));
    setDirtyByPath((prev) => {
      const next = { ...prev };
      delete next[id];
      return next;
    });
    if (activeId === id) {
      setActiveId(remaining.length > 0 ? remaining[remaining.length - 1].id : null);
    }
  };

  const startPanelResize = (side: 'left' | 'right') => (e: React.MouseEvent) => {
    e.preventDefault();
    const startX = e.clientX;
    const startLeft = leftWidth;
    const startRight = rightWidth;
    const onMove = (moveEvent: MouseEvent) => {
      const delta = moveEvent.clientX - startX;
      if (side === 'left') {
        setLeftWidth(Math.min(MAX_PANEL_WIDTH, Math.max(MIN_PANEL_WIDTH, startLeft + delta)));
      } else {
        setRightWidth(Math.min(MAX_PANEL_WIDTH, Math.max(MIN_PANEL_WIDTH, startRight - delta)));
      }
    };
    const onUp = () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  };

  const activeEOL = activeId ? eolByPath[activeId] ?? null : null;
  const draftKey = session?.id ?? 'none';
  const classic = centerTab === 'classic';
  const newChat = () => { createSession({ workspace }); setCenterTab('chat'); };

  // Chats, widths and colours are kept in the browser, so the server cannot draw them.
  if (!isMounted) return <div className="h-full bg-surface" />;

  return (
    <div className="flex h-full overflow-hidden bg-surface">
      {!leftCollapsed && (
        <aside className="relative flex flex-shrink-0 flex-col bg-surface-raised" style={{ width: leftWidth }}>
          <div className="flex items-center gap-2 px-4 pb-2 pt-3">
            <Nailong size={24} />
            <span className="flex-1 font-serif text-xl text-gray-100">Nailong</span>
            <IconButton label="Hide the sidebar" onClick={() => setLeftCollapsed(true)}><PanelLeft size={16} /></IconButton>
          </div>
          <div className="px-2">
            <button onClick={newChat} className="flex w-full items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm text-gray-200 hover:bg-surface-elevated">
              <Plus size={16} className="text-gray-500" />
              New chat
            </button>
            <button onClick={() => setShowChatSearch(true)} title="Ctrl+Shift+F" className="flex w-full items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm text-gray-200 hover:bg-surface-elevated">
              <Search size={16} className="text-gray-500" />
              Search chats
            </button>
          </div>
          <div className="px-4 pb-2 pt-3">
            <Tabs<SidebarTab>
              wide
              shown={sidebarTab}
              onShow={setSidebarTab}
              tabs={[
                { name: 'projects', label: 'Chats' },
                { name: 'files', label: 'Files' },
                { name: 'git', label: 'Git' },
                ...(classic || sidebarTab === 'agents' ? [{ name: 'agents' as const, label: 'Agents' }] : []),
              ]}
            />
          </div>
          <div className="flex-1 overflow-hidden">
            {sidebarTab === 'projects' ? (
              <ProjectSidebar />
            ) : sidebarTab === 'files' ? (
              <FileExplorer
                onFileSelect={handleFileSelect}
                selectedPath={activeFilePath ?? undefined}
                onTerminalToggle={() => setShowTerminal(!showTerminal)}
              />
            ) : sidebarTab === 'git' ? (
              <GitPanel />
            ) : (
              <AgentList onManageClick={() => setShowAgentManager(true)} />
            )}
          </div>
          {isMounted && (
            <SideMenu
              condition={activeCondition as ExperimentalCondition}
              onCondition={handleSelectCondition}
              entries={[
                { label: 'Settings', onClick: () => setSettings('models') },
                { label: 'Classic agent chat', onClick: () => setCenterTab('classic') },
              ]}
            />
          )}
          <div
            onMouseDown={startPanelResize('left')}
            className="absolute right-0 top-0 h-full w-1 cursor-col-resize transition-colors hover:bg-surface-overlay"
          />
        </aside>
      )}

      {settings && (
        <SettingsPage
          section={settings}
          workspace={workspace}
          onSection={setSettings}
          onClose={() => setSettings(null)}
          onClassicAgents={() => setShowAgentManager(true)}
          onClassicProviders={() => setShowProviderManager(true)}
          onOpenChat={(id, title) => openChat(id, title, workspace)}
          onAsk={(text) => { setDrafts((prev) => ({ ...prev, [draftKey]: text })); setSettings(null); setCenterTab('chat'); }}
        />
      )}
      <div className={clsx('min-w-0 flex-1 flex-col', settings ? 'hidden' : 'flex')}>
        <header className="flex h-12 flex-shrink-0 items-center gap-2 px-3">
          {leftCollapsed && (
            <>
              <IconButton label="Show the sidebar" onClick={() => setLeftCollapsed(false)}><PanelLeft size={16} /></IconButton>
              <IconButton label="New chat" onClick={newChat}><Plus size={16} /></IconButton>
            </>
          )}
          <span className="min-w-0 flex-1 truncate px-1 text-sm text-gray-300">
            {isMounted && session && session.title !== 'New session' ? session.title : ''}
          </span>
          <Tabs<CenterTab>
            shown={centerTab}
            onShow={setCenterTab}
            tabs={[
              { name: 'chat', label: 'Chat' },
              { name: 'gates', label: 'Gates' },
              { name: 'map', label: 'Map' },
              ...(hasForks || centerTab === 'forks' ? [{ name: 'forks' as const, label: 'Forks' }] : []),
              { name: 'changes', label: 'Changes' },
              { name: 'evidence', label: 'Evidence' },
              { name: 'editor', label: 'Editor', mark: isAnyFileDirty },
              ...(classic ? [{ name: 'classic' as const, label: 'Classic agents' }] : []),
            ]}
          />
          <IconButton label="Terminal" active={showTerminal} onClick={() => setShowTerminal(!showTerminal)}><SquareTerminal size={16} /></IconButton>
          <IconButton label={rightCollapsed ? 'Show details' : 'Hide details'} active={!rightCollapsed} onClick={() => setRightCollapsed(!rightCollapsed)}><PanelRight size={16} /></IconButton>
        </header>

        {classic ? <GateStepper /> : centerTab !== 'gates' && <FlowGates board={gates.board} onShow={(gate) => { setShownGate(gate); setCenterTab('gates'); }} />}

        <div className="flex min-h-0 flex-1">
        <main className="flex min-w-0 flex-1 flex-col overflow-hidden">
          {/* Open-file tab strip */}
          {centerTab === 'editor' && shownFiles.length > 0 && (
            <div className="flex items-center border-b border-surface-overlay bg-surface-raised flex-shrink-0 overflow-x-auto">
              {shownFiles.map((f) => (
                <button
                  key={f.id}
                  onClick={() => setActiveId(f.id)}
                  className={clsx(
                    'flex items-center gap-1.5 px-3 py-1.5 text-xs border-r border-surface-overlay transition-colors flex-shrink-0',
                    f.id === activeId ? 'bg-surface text-gray-100' : 'text-gray-500 hover:text-gray-300',
                  )}
                >
                  {f.locked && <Lock size={10} className="text-warning flex-shrink-0" />}
                  <span className="truncate max-w-[140px]">{pathSegments(f.path).pop()}</span>
                  {dirtyByPath[f.id] && <span className="w-1.5 h-1.5 rounded-full bg-warning flex-shrink-0" />}
                  <span
                    role="button"
                    tabIndex={0}
                    onClick={(e) => { e.stopPropagation(); handleCloseTab(f.id); }}
                    onKeyDown={(e) => { if (e.key === 'Enter') { e.stopPropagation(); handleCloseTab(f.id); } }}
                    className="ml-1 text-gray-600 hover:text-gray-100 flex-shrink-0"
                    title="Close tab"
                  >
                    <X size={11} />
                  </span>
                </button>
              ))}
            </div>
          )}

          {/* Content */}
          <div className="flex-1 overflow-hidden">
            {!isMounted ? null : centerTab === 'chat' ? (
              <AgentChatPanel
                chat={chat}
                manual={(session?.condition ?? activeCondition) === 'manual'}
                draft={drafts[draftKey] ?? ''}
                onDraft={(text) => setDrafts((prev) => ({ ...prev, [draftKey]: text }))}
                onSend={(text, how) => void handleSend(text, how)}
                onOpenFile={(path) => void handleFileSelect(path)}
                onFork={handleFork}
                start={<StartHere onTask={(text) => setDrafts((prev) => ({ ...prev, [draftKey]: text }))} />}
              />
            ) : centerTab === 'gates' ? (
              <GatesPanel
                gates={gates}
                shown={shownGate}
                onShow={setShownGate}
                onAsk={(text) => { setDrafts((prev) => ({ ...prev, [draftKey]: text })); setCenterTab('chat'); }}
                onOpenFile={(path) => void handleFileSelect(path)}
                onChipDesign={() => { createSession({ workspace: REPOSITORY }); }}
                onNumber={(report, number) => setAsked({ workspace, report, number })}
                workspace={workspace}
              />
            ) : centerTab === 'map' ? (
              <MapPanel
                workspace={workspace}
                version={done}
                board={gates.board}
                onOpenFile={(path) => void handleFileSelect(path)}
                onGate={(gate) => { setShownGate(gate); setCenterTab('gates'); }}
                onAsk={(text) => { setDrafts((prev) => ({ ...prev, [draftKey]: text })); setCenterTab('chat'); }}
              />
            ) : centerTab === 'forks' ? (
              <ForksPanel
                state={forks}
                open={session?.id ?? null}
                onOpenChat={(id, title, copy) => openChat(id, title, inFork(workspace, copy))}
                onNumber={(report, number, copy) => setAsked({ workspace: inFork(workspace, copy), report, number })}
              />
            ) : centerTab === 'changes' ? (
              <ChangesPanel
                chat={chat}
                onSend={(text) => void handleSend(text)}
                onOpenFile={(path) => void handleFileSelect(path)}
              />
            ) : centerTab === 'evidence' ? (
              <EvidencePanel workspace={workspace} chat={session?.id ?? null} version={done} />
            ) : centerTab === 'classic' ? (
              <ChatArea />
            ) : null}
            {isMounted && (
              // Stays mounted, so that what was typed is not lost when another tab is opened.
              <div className={clsx('flex-col h-full overflow-hidden', centerTab === 'editor' ? 'flex' : 'hidden')}>
                <div className="flex-1 overflow-hidden relative">
                  {loadingFile && (
                    <div className="absolute inset-0 z-10 flex items-center justify-center bg-surface text-xs text-gray-500 gap-2">
                      <RefreshCw size={14} className="animate-spin" />
                      Loading file…
                    </div>
                  )}
                  {activeFilePath === null && !loadingFile && (
                    <p className="flex h-full items-center justify-center text-sm text-gray-500">Choose a file under Files.</p>
                  )}
                  {openFiles.map((f) => (
                      <div key={f.id} className={clsx('h-full', f.id === activeId && f.workspace === workspace ? 'block' : 'hidden')}>
                        {/\.vcd$/i.test(f.path) ? <Waveform content={f.content} /> : <FileView
                          path={f.path}
                          workspace={f.workspace}
                          version={f.workspace === workspace ? chat.view.filesVersion + outside : 0}
                          content={f.content}
                          onOpenFile={(path) => void handleFileSelect(path, f.workspace)}
                          readOnly={f.locked}
                          onDirtyChange={(d) => setDirtyByPath((prev) => (prev[f.id] === d ? prev : { ...prev, [f.id]: d }))}
                          onMetaChange={(meta) => setEolByPath((prev) => (prev[f.id] === meta.eol ? prev : { ...prev, [f.id]: meta.eol }))}
                        />}
                      </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </main>

        {!rightCollapsed && (
          <aside className="relative flex flex-shrink-0 flex-col border-l border-surface-overlay" style={{ width: rightWidth }}>
            <div
              onMouseDown={startPanelResize('right')}
              className="absolute left-0 top-0 h-full w-1 cursor-col-resize transition-colors hover:bg-surface-overlay"
            />
            {classic && (
              <div className="px-3 pb-2 pt-1">
                <Tabs<RightTab>
                  wide
                  shown={rightTab}
                  onShow={setRightTab}
                  tabs={[{ name: 'telemetry', label: 'Telemetry' }, { name: 'memory', label: 'Memory' }]}
                />
              </div>
            )}
            {!classic ? <ChatFacts view={chat.view} /> : rightTab === 'memory' ? <AgentSummaryPanel /> : <TelemetryPanel />}
          </aside>
        )}
        </div>

        {(classic || (centerTab === 'editor' && activeEOL)) && <StatusBar activeFileEOL={activeEOL} classic={classic} />}
      </div>

      {showAgentManager && (
        <Drawer title="Agents" width={720} onClose={() => setShowAgentManager(false)}><AgentManager /></Drawer>
      )}
      {showProviderManager && (
        <Drawer title="Model providers" width={720} onClose={() => setShowProviderManager(false)}><ProviderManager /></Drawer>
      )}

      {showTerminal && (
        <div className="fixed inset-0 z-30 flex items-center justify-center bg-black/30">
          <div
            className="dark relative overflow-hidden rounded-xl bg-surface-raised text-gray-100 shadow-float"
            style={{
              width: terminalSize?.width ?? '75vw',
              height: terminalSize?.height ?? '75vh',
            }}
          >
            <TerminalPanel sessionId={sessionId || 'default'} workspace={workspace} onClose={() => setShowTerminal(false)} />

            {/* Drag handle — bottom-right corner resize */}
            <div
              onMouseDown={(e) => {
                e.preventDefault();
                const container = e.currentTarget.parentElement as HTMLElement;
                const rect = container.getBoundingClientRect();
                const startX = e.clientX;
                const startY = e.clientY;
                const startWidth = rect.width;
                const startHeight = rect.height;

                const onMove = (moveEvent: MouseEvent) => {
                  setTerminalSize({
                    width: Math.max(420, startWidth + (moveEvent.clientX - startX)),
                    height: Math.max(240, startHeight + (moveEvent.clientY - startY)),
                  });
                };
                const onUp = () => {
                  window.removeEventListener('mousemove', onMove);
                  window.removeEventListener('mouseup', onUp);
                };
                window.addEventListener('mousemove', onMove);
                window.addEventListener('mouseup', onUp);
              }}
              className="absolute bottom-0 right-0 w-4 h-4 cursor-nwse-resize text-gray-500 hover:text-accent transition-colors"
              title="Drag to resize"
            >
              <svg viewBox="0 0 16 16" className="w-full h-full">
                <path d="M14 14L14 9M14 14L9 14M14 14L5 5" stroke="currentColor" strokeWidth="1.5" fill="none" strokeLinecap="round" />
              </svg>
            </div>
          </div>
        </div>
      )}

      {asked && (
        <TraceDrawer asked={asked} onClose={() => setAsked(null)} onOpenChat={openChatOfFork} onOpenFile={(path) => openFileOf(asked.workspace, path)} onLearned={lookAtGates} />
      )}
      {showChatSearch && (
        <ChatSearch
          workspaces={everywhere}
          nameOf={folderName}
          onOpen={(found) => openChat(found.id, found.title, found.workspace)}
          onClose={() => setShowChatSearch(false)}
        />
      )}
      {showFileSearch && (
        <FileSearchModal
          condition={workspace}
          onSelect={handleFileSelect}
          onClose={() => setShowFileSearch(false)}
        />
      )}

      {showCommandPalette && (
        <CommandPaletteModal
          commands={[
            { id: 'toggle-terminal', label: 'Toggle Terminal', category: 'View', action: () => setShowTerminal((v) => !v) },
            { id: 'toggle-left', label: 'Toggle Left Sidebar', category: 'View', action: () => setLeftCollapsed(!leftCollapsed) },
            { id: 'toggle-right', label: 'Toggle Right Panel', category: 'View', action: () => setRightCollapsed(!rightCollapsed) },
            { id: 'tab-chat', label: 'Switch to Chat', category: 'Navigate', action: () => setCenterTab('chat') },
            { id: 'tab-map', label: 'Switch to Map', category: 'Navigate', action: () => setCenterTab('map') },
            { id: 'tab-forks', label: 'Switch to Forks', category: 'Navigate', action: () => setCenterTab('forks') },
            { id: 'search-chats', label: 'Search All Chats', category: 'Navigate', action: () => setShowChatSearch(true) },
            { id: 'tab-changes', label: 'Switch to Changes', category: 'Navigate', action: () => setCenterTab('changes') },
            { id: 'tab-evidence', label: 'Switch to Evidence', category: 'Navigate', action: () => setCenterTab('evidence') },
            { id: 'tab-classic', label: 'Switch to Classic agents', category: 'Navigate', action: () => setCenterTab('classic') },
            { id: 'new-chat', label: 'New Chat', category: 'Chat', action: newChat },
            { id: 'tab-editor', label: 'Switch to Editor', category: 'Navigate', action: () => setCenterTab('editor') },
            { id: 'sidebar-files', label: 'Show Files', category: 'Navigate', action: () => setSidebarTab('files') },
            { id: 'sidebar-agents', label: 'Show Agents', category: 'Navigate', action: () => setSidebarTab('agents') },
            { id: 'sidebar-history', label: 'Show History', category: 'Navigate', action: () => setSidebarTab('projects') },
            { id: 'details', label: 'Show Details of the Chat', category: 'Navigate', action: () => setRightCollapsed(false) },
            ...(['general', 'models', 'agents', 'permissions', 'memory', 'learning', 'schedules', 'usage', 'git'] as const).map((name) => ({
              id: `settings-${name}`,
              label: `Settings: ${name.replace(/^./, (letter) => letter.toUpperCase())}`,
              category: 'Settings',
              action: () => setSettings(name),
            })),
            { id: 'file-search', label: 'Search Files…', category: 'Navigate', action: () => setShowFileSearch(true) },
            ...CONDITIONS.map((c) => ({
              id: `condition-${c.id}`,
              label: `Switch Condition: ${c.label}`,
              category: 'Condition',
              action: () => handleSelectCondition(c.id as ExperimentalCondition),
            })),
          ]}
          onClose={() => setShowCommandPalette(false)}
        />
      )}
    </div>
  );
}
