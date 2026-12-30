import fs from 'fs';
import path from 'path';
import { EXPERIMENTAL_CONDITIONS } from '@agent_design/shared/constants';
import { ConfigManager } from '../config/ConfigManager';
import { ProjectRepository } from '../db/repositories/ProjectRepository';

/** The folder of this repository, where the specification and the tools of the chip flow are. */
export const REPOSITORY = 'repository';
const PROJECT = 'project:';

/**
 * The folder that a chat, the file tree, git and lint work in. `key` is `repository`,
 * `project:<id>` or the name of an experimental condition, which has a folder of its own.
 */
export function workspaceDir(key: unknown): string {
  const name = typeof key === 'string' && key ? key : 'agent-assisted';
  if (name === REPOSITORY) return path.resolve(process.cwd(), '../..');
  if (name.startsWith(PROJECT)) {
    const project = new ProjectRepository().getProject(name.slice(PROJECT.length));
    if (!project) throw new Error('This project does not exist any more.');
    return project.workspaceDir;
  }
  if (!Object.hasOwn(EXPERIMENTAL_CONDITIONS, name)) throw new Error(`Unknown workspace: ${name}`);
  const root = ConfigManager.getInstance().get().paths.workspaceRoot
    ?? path.resolve(process.cwd(), '../../workspaces');
  return path.join(root, `condition_${name}`);
}

export function madeWorkspaceDir(key: unknown): string {
  const dir = workspaceDir(key);
  fs.mkdirSync(dir, { recursive: true });
  return dir;
}
