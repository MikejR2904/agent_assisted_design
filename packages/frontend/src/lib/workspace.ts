import { useSessionStore, type ChatSession } from '@/lib/stores/sessionStore';

/** The folder of this repository, with the specification and the gates of the chip flow. */
export const REPOSITORY = 'repository';

/** The name by which the backend knows the folder a chat works in. */
export function workspaceOf(session: ChatSession): string {
  return session.workspace ?? (session.projectId ? `project:${session.projectId}` : session.condition);
}

/** The folder that the file tree, git, the editor and the terminal show: that of the open chat. */
export function useWorkspace(): string {
  return useSessionStore((state) => {
    const session = state.sessions.find((item) => item.id === state.activeSessionId);
    return session ? workspaceOf(session) : state.activeCondition;
  });
}
