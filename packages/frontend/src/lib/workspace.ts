import { useSessionStore, type ChatSession } from '@/lib/stores/sessionStore';

/** The folder of this repository, with the specification and the gates of the chip flow. */
export const REPOSITORY = 'repository';

/** The name by which the backend knows the folder a chat works in. */
export function workspaceOf(session: ChatSession): string {
  return session.workspace ?? (session.projectId ? `project:${session.projectId}` : session.condition);
}

/** The folder a fork with its own files came from. Other folders are their own. */
export const baseOf = (workspace: string): string => workspace.replace(/#[0-9a-f]{8}$/, '');

/** The fork whose files these are, if they are those of one. */
export const forkOf = (workspace: string): string | null => /#([0-9a-f]{8})$/.exec(workspace)?.[1] ?? null;

export const inFork = (workspace: string, copy: string | null): string =>
  copy === null ? baseOf(workspace) : `${baseOf(workspace)}#${copy}`;

/** The folder that the file tree, git, the editor and the terminal show: that of the open chat. */
export function useWorkspace(): string {
  return useSessionStore((state) => {
    const session = state.sessions.find((item) => item.id === state.activeSessionId);
    return session ? workspaceOf(session) : state.activeCondition;
  });
}
