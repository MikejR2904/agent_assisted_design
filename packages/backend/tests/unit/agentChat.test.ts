import fs from 'fs';
import http, { type IncomingMessage } from 'http';
import os from 'os';
import path from 'path';
import express from 'express';
import simpleGit from 'simple-git';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';

const root = fs.mkdtempSync(path.join(os.tmpdir(), 'workbench-'));
process.env.WORKSPACE_ROOT = path.join(root, 'workspaces');
process.env.TELEMETRY_ROOT = path.join(root, 'telemetry');
process.env.FRONTEND_URL = 'http://localhost:3000';

const { engineEnvironment, enginePython } = await import('../../src/agent-chat/AgentChatEngine');
const { isFromThisComputer } = await import('../../src/middleware/thisComputer');
const { workspaceDir } = await import('../../src/services/workspaceDirs');
const { ProjectService } = await import('../../src/services/ProjectService');
const { GitService } = await import('../../src/services/GitService');
const { agentChatRouter } = await import('../../src/routes/agentChat.routes');

const request = (remoteAddress: string, origin?: string, headers = {}) =>
  ({
    socket: { remoteAddress },
    headers: { host: 'localhost:5000', origin, ...headers },
  }) as unknown as IncomingMessage;

describe('who may reach the agent', () => {
  it('is not another computer that asks through the page server', () => {
    const through = (from: string, host: string) =>
      request('127.0.0.1', undefined, { 'x-forwarded-for': from, 'x-forwarded-host': host });
    expect(isFromThisComputer(through('::ffff:127.0.0.1', 'localhost:3000'))).toBe(true);
    expect(isFromThisComputer(through('::ffff:192.168.1.7', 'localhost:3000'))).toBe(false);
    expect(isFromThisComputer(through('::1', '192.168.1.2:3000'))).toBe(false);
  });

  it('is the page on this computer and nobody else', () => {
    expect(isFromThisComputer(request('127.0.0.1', 'http://localhost:3000'))).toBe(true);
    expect(isFromThisComputer(request('::1'))).toBe(true);
    expect(isFromThisComputer(request('192.168.1.7', 'http://localhost:3000'))).toBe(false);
    expect(isFromThisComputer(request('127.0.0.1', 'https://elsewhere.example'))).toBe(false);
    expect(isFromThisComputer(request('127.0.0.1', 'null'))).toBe(false);
    expect(isFromThisComputer(request('::1', undefined, { host: '[::1]:5000' }))).toBe(true);
    expect(isFromThisComputer(request('::1', undefined, { host: 'renamed.example:5000' }))).toBe(false);
  });
});

describe('the environment of the agent', () => {
  it('holds none of the tokens it could approve itself with', () => {
    const env = engineEnvironment(
      { PATH: 'p', AGENT_RUNTIME_APPROVER_TOKEN: 'a', AGENT_RUNTIME_AUTH_TOKEN: 'b', JWT_SECRET: 'c' },
      'mine',
    );
    expect(env).toMatchObject({ PATH: 'p', AGENT_CHAT_TOKEN: 'mine' });
    expect(Object.values(env)).not.toEqual(expect.arrayContaining(['a']));
    expect(Object.values(env)).not.toEqual(expect.arrayContaining(['b']));
    expect(Object.values(env)).not.toEqual(expect.arrayContaining(['c']));
  });

  it('comes from the named Python, or is missing', () => {
    expect(enginePython({ AGENT_CHAT_PYTHON: 'py' }, root)).toBe('py');
    expect(enginePython({}, path.join(root, 'nowhere/at/all'))).toBeNull();
  });
});

describe('the folder of a workspace', () => {
  it('is that of the condition, the project or the repository', async () => {
    expect(workspaceDir(undefined)).toBe(path.join(root, 'workspaces', 'condition_agent-assisted'));
    expect(workspaceDir('repository')).toBe(path.resolve(process.cwd(), '../..'));
    expect(() => workspaceDir('x/../../..')).toThrow('Unknown workspace');
    expect(() => workspaceDir('project:none')).toThrow('does not exist');
    expect(() => workspaceDir('toString')).toThrow('Unknown workspace');
  });

  it('is that of a fork while its files are there, and then the one it came from', () => {
    const folder = path.join(root, 'workspaces', 'condition_hitl');
    const files = path.join(folder, '.nailong', 'copies', '1a2b3c4d', 'files');
    expect(workspaceDir('hitl#1a2b3c4d')).toBe(folder);
    fs.mkdirSync(files, { recursive: true });
    expect(workspaceDir('hitl#1a2b3c4d')).toBe(files);
    expect(() => workspaceDir('hitl#../../x')).toThrow('Unknown workspace');
    expect(() => workspaceDir('nothing#1a2b3c4d')).toThrow('Unknown workspace');
  });

  it('stays when a project that only opened it is deleted', async () => {
    const service = new ProjectService('', path.join(root, 'workspaces'), path.join(root, 'none'));
    const mine = path.join(root, 'mine');
    fs.mkdirSync(mine);
    const opened = await service.createProject({ name: 'opened', description: '', folder: mine });
    const made = await service.createProject({ name: 'made', description: '' });
    expect(workspaceDir(`project:${opened.id}`)).toBe(mine);
    expect(fs.existsSync(made.workspaceDir)).toBe(true);
    await service.deleteProject(opened.id);
    await service.deleteProject(made.id);
    expect(fs.existsSync(mine)).toBe(true);
    expect(fs.existsSync(made.workspaceDir)).toBe(false);
    await expect(service.createProject({ name: 'x', description: '', folder: 'relative' }))
      .rejects.toThrow('whole path');
  });
});

describe('the routes of a chat', () => {
  const seen: { method?: string; url?: string; body: string; authorization?: string }[] = [];
  let engine: http.Server;
  let site: http.Server;
  let address = '';

  const listen = (server: http.Server) =>
    new Promise<string>((resolve) => {
      server.listen(0, '127.0.0.1', () => {
        const at = server.address() as { port: number };
        resolve(`http://127.0.0.1:${at.port}`);
      });
    });

  beforeAll(async () => {
    engine = http.createServer((req, res) => {
      let body = '';
      req.on('data', (chunk) => { body += chunk; });
      req.on('end', () => {
        seen.push({ method: req.method, url: req.url, body, authorization: req.headers.authorization });
        if (req.url?.includes('/events')) {
          res.writeHead(200, { 'Content-Type': 'text/event-stream' });
          res.end('id: 8\ndata: {"seq":8}\n\n');
          return;
        }
        res.writeHead(req.url?.includes('missing') ? 404 : 200, { 'Content-Type': 'application/json' });
        res.end('{"error":"as it is"}');
      });
    });
    const url = await listen(engine);
    const app = express();
    app.use(express.json());
    app.use(agentChatRouter({ address: async () => ({ url, token: 'secret' }), stop: vi.fn() } as never));
    site = http.createServer(app);
    address = await listen(site);
  });

  afterAll(() => {
    engine.close();
    site.close();
  });

  it('give the engine the folder and never a path from the page', async () => {
    await fetch(`${address}/chats`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ id: 'a', workspace: 'hitl', condition: 'hitl', project: 'C:/' }),
    });
    const last = seen.at(-1)!;
    expect(JSON.parse(last.body)).toEqual({
      id: 'a', condition: 'hitl', project: path.join(root, 'workspaces', 'condition_hitl'),
    });
    expect(last.authorization).toBe('Bearer secret');
  });

  it('pass on what is asked and what went wrong', async () => {
    const found = await fetch(`${address}/chats/missing/files?find=a%20b`);
    expect(found.status).toBe(404);
    expect(await found.json()).toEqual({ error: 'as it is' });
    expect(seen.at(-1)!.url).toBe('/chats/missing/files?find=a%20b');
    const count = seen.length;
    expect((await fetch(`${address}/chats/a/..%2f..%2fsaved`)).status).toBe(404);
    expect(seen.length).toBe(count);
  });

  it('give the settings the folder of the workspace and pass on nothing else as one', async () => {
    await fetch(`${address}/settings/offers?workspace=hitl&name=lab&project=C:/`);
    const asked = new URL(seen.at(-1)!.url!, 'http://engine');
    expect(Object.fromEntries(asked.searchParams)).toEqual({
      project: path.join(root, 'workspaces', 'condition_hitl'), name: 'lab',
    });
    await fetch(`${address}/settings/remove-agent`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ workspace: 'hitl', place: 'here', name: 'x', project: 'C:/' }),
    });
    expect(seen.at(-1)!.url).toBe('/settings/remove-agent');
    expect(JSON.parse(seen.at(-1)!.body)).toEqual({
      place: 'here', name: 'x', project: path.join(root, 'workspaces', 'condition_hitl'),
    });
  });

  it('look through the folders that exist and leave out a project that is gone', async () => {
    await fetch(`${address}/search`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ find: 'fifo', workspaces: ['hitl', 'project:gone'] }),
    });
    expect(JSON.parse(seen.at(-1)!.body)).toEqual({
      find: 'fifo', folders: { hitl: path.join(root, 'workspaces', 'condition_hitl') },
    });
  });

  it('hand out a job, and give the engine the result as a file that is gone afterwards', async () => {
    const job = path.join(root, 'workspaces', 'condition_hitl', '.nailong', 'jobs', '0a0b0c0d');
    fs.mkdirSync(job, { recursive: true });
    fs.writeFileSync(path.join(job, 'job.zip'), 'zip');
    const got = await fetch(`${address}/jobs/0a0b0c0d?workspace=hitl`);
    expect([got.status, await got.text()]).toEqual([200, 'zip']);
    expect((await fetch(`${address}/jobs/00000000?workspace=hitl`)).status).toBe(404);
    await fetch(`${address}/jobs/back?workspace=hitl`, {
      method: 'POST', headers: { 'Content-Type': 'application/zip' }, body: 'result',
    });
    const sent = JSON.parse(seen.at(-1)!.body);
    expect(sent.project).toBe(path.join(root, 'workspaces', 'condition_hitl'));
    expect(path.basename(sent.file)).toMatch(/^nailong-result-/);
    expect(fs.existsSync(sent.file)).toBe(false);
  });

  it('continue the events after the last one the page saw', async () => {
    const stream = await fetch(`${address}/chats/a/events?after=2`, { headers: { 'Last-Event-ID': '7' } });
    expect(await stream.text()).toContain('data: {"seq":8}');
    expect(seen.at(-1)!.url).toBe('/chats/a/events?after=7');
  });
});

describe('git as the settings show it', () => {
  it('makes no repository by looking, and hides what stands before the @ of an address', async () => {
    const folder = path.join(root, 'looked-at');
    fs.mkdirSync(folder);
    const git = new GitService(folder);
    expect(await git.about()).toBeNull();
    expect(fs.existsSync(path.join(folder, '.git'))).toBe(false);
    fs.mkdirSync(path.join(folder, '.nailong', 'agents'), { recursive: true });
    fs.mkdirSync(path.join(folder, '.nailong', 'chats'));
    fs.writeFileSync(path.join(folder, '.nailong', 'agents', 'a.md'), 'a');
    fs.writeFileSync(path.join(folder, '.nailong', 'chats', 'c.jsonl'), 'said');
    await git.ensureRepo();
    expect((await simpleGit(folder).raw(['ls-files'])).trim()).toBe('.nailong/agents/a.md');
    await git.setIdentity('Somebody', 'somebody@example.com');
    await simpleGit(folder).addRemote('origin', 'https://me:token@git.example/a.git');
    expect(await git.about()).toMatchObject({
      name: 'Somebody', email: 'somebody@example.com',
      remotes: [{ name: 'origin', url: 'https://git.example/a.git' }],
    });
  });
});
