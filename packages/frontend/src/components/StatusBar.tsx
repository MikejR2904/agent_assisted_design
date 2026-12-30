'use client';

import { Wifi, WifiOff, Zap, Brain } from 'lucide-react';
import { useAgentStore } from '@/lib/stores/agentStore';
import { useTelemetryStore } from '@/lib/stores/telemetryStore';
import { useChatStore } from '@/lib/stores/chatStore';
import { clsx } from 'clsx';

interface StatusBarProps {
  activeFileEOL: 'LF' | 'CRLF' | null;
  /** The agent, gate and tokens below are those of the classic chat. */
  classic: boolean;
}

export function StatusBar({ activeFileEOL, classic }: StatusBarProps) {
  const { agents, activeAgentId } = useAgentStore();
  const { metrics, currentGate } = useTelemetryStore();
  const { connectionError } = useChatStore();

  const activeAgent = agents.find((a) => a.id === activeAgentId);
  const isConnected = !connectionError;

  return (
    <div className="flex items-center justify-between px-3 h-7 border-t border-surface-overlay text-xs text-gray-500 flex-shrink-0">
      <div className="flex items-center gap-3 min-w-0">
        {classic && <span className={clsx('flex items-center gap-1', isConnected ? 'text-success' : 'text-error')} title={connectionError ?? 'Connected'}>
          {isConnected ? <Wifi size={11} /> : <WifiOff size={11} />}
          {isConnected ? 'Connected' : 'Disconnected'}
        </span>}
        {classic && activeAgent && (
          <span className="flex items-center gap-1 truncate" title="Active agent">
            <Brain size={11} className="text-accent flex-shrink-0" />
            {activeAgent.name}
          </span>
        )}
        {classic && <span title="Gate progress">Gate: <span className="text-accent">{currentGate}</span></span>}
        {classic && (
          <span className="flex items-center gap-1" title="Total tokens used this session">
            <Zap size={11} />
            {(metrics?.totalTokens ?? 0).toLocaleString()} tokens
          </span>
        )}
      </div>

      <div className="flex items-center gap-3">
        {activeFileEOL && <span title="Line ending">{activeFileEOL}</span>}
      </div>
    </div>
  );
}
