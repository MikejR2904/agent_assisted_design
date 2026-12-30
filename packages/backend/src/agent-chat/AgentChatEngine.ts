import { spawn, type ChildProcess } from 'child_process';
import crypto from 'crypto';
import fs from 'fs';
import path from 'path';
import { logger } from '../utils/logger';

const REPO_ROOT = path.resolve(process.cwd(), '../..');
const START_TIMEOUT_MS = 60_000;

// Not for the agent: with these a command it runs could approve its own requests or sign a token.
const SECRETS = ['AGENT_CHAT_TOKEN', 'AGENT_RUNTIME_AUTH_TOKEN', 'AGENT_RUNTIME_APPROVER_TOKEN', 'JWT_SECRET'];

export interface EngineAddress {
  url: string;
  token: string;
}

export class EngineUnavailableError extends Error {}

/** The Python that has nailong: the one that is named, or that of the SDK beside this repository. */
export function enginePython(env: NodeJS.ProcessEnv = process.env, root = REPO_ROOT): string | null {
  if (env.AGENT_CHAT_PYTHON) return env.AGENT_CHAT_PYTHON;
  const venv = path.resolve(root, '../nailong-agent-sdk/apps/nailong_cli/.venv');
  const found = [path.join(venv, 'Scripts/python.exe'), path.join(venv, 'bin/python')];
  return found.find((candidate) => fs.existsSync(candidate)) ?? null;
}

export function engineEnvironment(env: NodeJS.ProcessEnv, token: string): NodeJS.ProcessEnv {
  const kept = { ...env };
  for (const name of SECRETS) delete kept[name];
  return { ...kept, AGENT_CHAT_TOKEN: token, PYTHONIOENCODING: 'utf-8' };
}

/**
 * Starts tools/flow_agent when the first chat needs it, and again if it ended. It listens on this
 * computer only, on a free port, with a token made here. Set AGENT_CHAT_URL and AGENT_CHAT_TOKEN
 * to use one that runs already.
 */
export class AgentChatEngine {
  private child: ChildProcess | null = null;
  private starting: Promise<EngineAddress> | null = null;

  /** Asking for the list of chats must not be what starts the agent. */
  get running(): boolean {
    return this.starting !== null || Boolean(process.env.AGENT_CHAT_URL);
  }

  address(): Promise<EngineAddress> {
    const { AGENT_CHAT_URL: url, AGENT_CHAT_TOKEN: token } = process.env;
    if (url && token) return Promise.resolve({ url: url.replace(/\/$/, ''), token });
    this.starting ??= this.start().catch((err: unknown) => {
      this.starting = null;
      throw err;
    });
    return this.starting;
  }

  stop(): void {
    // The program ends when its input closes, and closes its chats first.
    this.child?.stdin?.end();
    this.child = null;
    this.starting = null;
  }

  private start(): Promise<EngineAddress> {
    const python = enginePython();
    if (!python) {
      return Promise.reject(new EngineUnavailableError(
        'The agent is not set up: set AGENT_CHAT_PYTHON to a Python that has nailong_cli installed.',
      ));
    }
    const token = crypto.randomBytes(32).toString('hex');
    const child = spawn(python, ['-m', 'tools.flow_agent', '--port', '0', '--stop-with-parent'], {
      cwd: REPO_ROOT,
      env: engineEnvironment(process.env, token),
      stdio: ['pipe', 'pipe', 'pipe'],
      windowsHide: true,
    });
    this.child = child;
    return new Promise((resolve, reject) => {
      let said = '';
      const fail = (why: string) => {
        clearTimeout(timer);
        reject(new EngineUnavailableError(`The agent did not start: ${why}`));
      };
      const timer = setTimeout(() => {
        child.kill();
        fail(`nothing was heard from it for ${START_TIMEOUT_MS / 1000} seconds`);
      }, START_TIMEOUT_MS);
      child.stdout.on('data', (chunk: Buffer) => {
        const url = /listens on (http:\/\/127\.0\.0\.1:\d+)/.exec(chunk.toString())?.[1];
        if (!url) return;
        clearTimeout(timer);
        logger.info(`Agent chat engine runs at ${url}`);
        resolve({ url, token });
      });
      child.stderr.on('data', (chunk: Buffer) => {
        said = (said + chunk.toString()).slice(-2000);
      });
      child.on('error', (err) => fail(err.message));
      child.on('exit', (code) => {
        logger.warn('Agent chat engine ended', { code });
        if (this.child === child) {
          this.child = null;
          this.starting = null;
        }
        fail(said.trim().split('\n').pop() || `it ended with code ${code}`);
      });
    });
  }
}
