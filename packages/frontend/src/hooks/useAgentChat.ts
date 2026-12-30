'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { agentChatApi } from '@/lib/agentChat/api';
import { addEvents, EMPTY_VIEW, type ChatView } from '@/lib/agentChat/view';
import type { ChatEvent } from '@/lib/agentChat/types';
import type { ChatSession } from '@/lib/stores/sessionStore';
import { workspaceOf } from '@/lib/workspace';

const DRAW_EVERY_MS = 40;
const TRY_AGAIN_MS = 3000;

export interface AgentChat {
  id: string | null;
  view: ChatView;
  problem: string | null;
  connected: boolean;
  /** Does something with the chat and shows what went wrong. Says whether it worked. */
  attempt: (work: (id: string) => Promise<unknown>) => Promise<boolean>;
  dismissProblem: () => void;
}

/** Holds the connection to the chat of a session, and picks it up again when it breaks. */
export function useAgentChat(session: ChatSession | null): AgentChat {
  const [view, setView] = useState<ChatView>(EMPTY_VIEW);
  const [problem, setProblem] = useState<string | null>(null);
  const [connected, setConnected] = useState(false);
  const id = session && session.condition !== 'manual' ? session.id : null;
  const workspace = session ? workspaceOf(session) : '';
  const condition = session?.condition ?? '';
  const lastSeen = useRef(0);

  useEffect(() => {
    setView(EMPTY_VIEW);
    setProblem(null);
    setConnected(false);
    lastSeen.current = 0;
    if (!id) return;

    let source: EventSource | null = null;
    let again: ReturnType<typeof setTimeout> | undefined;
    let drawing: ReturnType<typeof setTimeout> | undefined;
    let waiting: ChatEvent[] = [];
    let left = false;

    const draw = () => {
      drawing = undefined;
      const events = waiting;
      waiting = [];
      setView((shown) => addEvents(shown, events));
    };

    const connect = async () => {
      try {
        await agentChatApi.open(id, workspace, condition);
      } catch (err) {
        if (left) return;
        setProblem((err as Error).message);
        again = setTimeout(connect, TRY_AGAIN_MS);
        return;
      }
      if (left) return;
      source = agentChatApi.events(id, lastSeen.current);
      source.onopen = () => {
        setConnected(true);
        setProblem(null);
      };
      source.onmessage = (message) => {
        const event = JSON.parse(message.data) as ChatEvent;
        if ('seq' in event) lastSeen.current = Math.max(lastSeen.current, event.seq);
        waiting.push(event);
        drawing ??= setTimeout(draw, DRAW_EVERY_MS);
      };
      source.onerror = () => {
        setConnected(false);
        // The browser tries again by itself, unless the chat is not open there any more.
        if (source?.readyState === EventSource.CLOSED) again = setTimeout(connect, TRY_AGAIN_MS);
      };
    };
    void connect();

    return () => {
      left = true;
      source?.close();
      clearTimeout(again);
      clearTimeout(drawing);
    };
  }, [id, workspace, condition]);

  const attempt = useCallback(async (work: (chat: string) => Promise<unknown>) => {
    if (!id) return false;
    try {
      await work(id);
      setProblem(null);
      return true;
    } catch (err) {
      setProblem((err as Error).message);
      return false;
    }
  }, [id]);

  const dismissProblem = useCallback(() => setProblem(null), []);
  return { id, view, problem, connected, attempt, dismissProblem };
}
