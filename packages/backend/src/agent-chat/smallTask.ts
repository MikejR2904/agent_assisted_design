import { madeWorkspaceDir } from '../services/workspaceDirs';
import type { AgentChatEngine } from './AgentChatEngine';

export interface SmallTask {
  kind: string;
  instructions: string;
  text: string;
  workspace: unknown;
}

export type AskSmall = (task: SmallTask) => Promise<string>;

/** One question to the small model of the settings, so that one key serves the whole page. */
export function smallTasks(engine: AgentChatEngine): AskSmall {
  return async ({ workspace, ...task }) => {
    const project = madeWorkspaceDir(workspace);
    const { url, token } = await engine.address();
    const answer = await fetch(`${url}/small`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...task, project }),
    });
    const found = await answer.json() as { text?: string; error?: string };
    if (!answer.ok) throw new Error(found.error ?? answer.statusText);
    return found.text ?? '';
  };
}
