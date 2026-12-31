import { randomUUID } from 'crypto';
import fs from 'fs';
import os from 'os';
import path from 'path';
import { raw, Router, type Request, type Response } from 'express';
import { AgentChatEngine, EngineUnavailableError } from '../agent-chat/AgentChatEngine';
import { onlyThisComputer } from '../middleware/thisComputer';
import { madeWorkspaceDir, workspaceDir } from '../services/workspaceDirs';
import { logger } from '../utils/logger';

const CHAT = /^[A-Za-z0-9][A-Za-z0-9-]{0,63}$/;

/**
 * The chat of the page. The agent runs in tools/flow_agent, which only this router knows how to
 * reach. It passes requests on and keeps the stream of events of a chat open.
 */
export function agentChatRouter(engine = new AgentChatEngine()): Router {
  const router = Router();
  router.use(onlyThisComputer);

  const pass = async (res: Response, method: string, path: string, body?: unknown): Promise<void> => {
    const { url, token } = await engine.address();
    const answer = await fetch(url + path, {
      method,
      headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    res.status(answer.status).json(await answer.json());
  };

  const handled = (work: (req: Request, res: Response) => Promise<void>) =>
    async (req: Request, res: Response): Promise<void> => {
      try {
        await work(req, res);
      } catch (err) {
        const message = (err as Error).message;
        logger.error('Agent chat error', { err: message });
        if (res.headersSent) {
          res.end();
          return;
        }
        res.status(err instanceof EngineUnavailableError ? 503 : 502).json({ error: message });
      }
    };

  // POST /api/agent-chat/chats { id, workspace, condition } — start a chat or go on with it.
  router.post('/chats', handled(async (req, res) => {
    const { id, workspace, condition } = req.body as Record<string, unknown>;
    let project: string;
    try {
      project = madeWorkspaceDir(workspace);
    } catch (err) {
      res.status(400).json({ error: (err as Error).message });
      return;
    }
    await pass(res, 'POST', '/chats', { id, project, condition });
  }));

  // GET /api/agent-chat/chats — the chats that are open, and which of them wait for the person.
  router.get('/chats', handled(async (_req, res) => {
    if (!engine.running) {
      res.json({ chats: [] });
      return;
    }
    await pass(res, 'GET', '/chats');
  }));

  // GET /api/agent-chat/saved?workspace= — the chats held in a workspace.
  router.get('/saved', handled(async (req, res) => {
    const project = encodeURIComponent(madeWorkspaceDir(req.query.workspace));
    await pass(res, 'GET', `/saved?project=${project}`);
  }));

  // GET /api/agent-chat/gates?workspace= — the gates of the chip flow and what each one needs.
  router.get('/gates', handled(async (req, res) => {
    const project = encodeURIComponent(madeWorkspaceDir(req.query.workspace));
    await pass(res, 'GET', `/gates?project=${project}`);
  }));

  // GET /api/agent-chat/map?workspace= — the design as its specification describes it.
  router.get('/map', handled(async (req, res) => {
    const project = encodeURIComponent(madeWorkspaceDir(req.query.workspace));
    await pass(res, 'GET', `/map?project=${project}`);
  }));

  // POST /api/agent-chat/gates/decide or /key { workspace, … } — a person signs, or gets a key to.
  router.post('/gates/:what(decide|key)', handled(async (req, res) => {
    const { workspace, ...given } = req.body as Record<string, unknown>;
    await pass(res, 'POST', `/gates/${req.params.what}`, { ...given, project: madeWorkspaceDir(workspace) });
  }));

  // GET /api/agent-chat/trace?workspace=&report=&number= — where a number comes from.
  router.get('/trace', handled(async (req, res) => {
    const asked = new URLSearchParams({
      project: madeWorkspaceDir(req.query.workspace),
      report: String(req.query.report ?? ''),
      number: String(req.query.number ?? ''),
    });
    await pass(res, 'GET', `/trace?${asked}`);
  }));

  // GET /api/agent-chat/evidence?workspace=&chat= — whether the record of a chat is whole.
  router.get('/evidence', handled(async (req, res) => {
    const asked = new URLSearchParams({
      project: madeWorkspaceDir(req.query.workspace),
      chat: String(req.query.chat ?? ''),
    });
    await pass(res, 'GET', `/evidence?${asked}`);
  }));

  // GET /api/agent-chat/log[/request|/folder]?workspace=&chat=&run=&turn=&name= — what the signed record holds.
  router.get(['/log', '/log/:part(request|folder)'], handled(async (req, res) => {
    const asked = new URLSearchParams({ project: madeWorkspaceDir(req.query.workspace) });
    for (const key of ['chat', 'run', 'turn', 'name']) {
      if (typeof req.query[key] === 'string') asked.set(key, req.query[key]);
    }
    await pass(res, 'GET', `/log${req.params.part ? `/${req.params.part}` : ''}?${asked}`);
  }));

  // GET /api/agent-chat/log/download?workspace=&chat= — all of it as a zip file.
  router.get('/log/download', handled(async (req, res) => {
    const file = path.join(os.tmpdir(), `nailong-log-${randomUUID()}.zip`);
    const { url, token } = await engine.address();
    const chat = String(req.query.chat ?? '');
    try {
      const made = await fetch(`${url}/log/pack`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ project: madeWorkspaceDir(req.query.workspace), chat, file }),
      });
      if (!made.ok) {
        res.status(made.status).json(await made.json());
        return;
      }
      await new Promise<void>((done, failed) => {
        res.download(file, `record-${chat.slice(0, 8)}.zip`, (err) => (err ? failed(err) : done()));
      });
    } finally {
      fs.rmSync(file, { force: true });
    }
  }));

  // GET /api/agent-chat/why?workspace=&report=&number= — why a number failed, as far as it is known.
  router.get('/why', handled(async (req, res) => {
    const asked = new URLSearchParams({
      project: madeWorkspaceDir(req.query.workspace),
      report: String(req.query.report ?? ''),
      number: String(req.query.number ?? ''),
    });
    await pass(res, 'GET', `/why?${asked}`);
  }));

  // POST /api/agent-chat/why/try, /job or /learn { workspace, report, number, … }
  router.post('/why/:what(try|job|learn)', handled(async (req, res) => {
    const { workspace, ...given } = req.body as Record<string, unknown>;
    await pass(res, 'POST', `/why/${req.params.what}`, { ...given, project: madeWorkspaceDir(workspace) });
  }));

  // GET /api/agent-chat/forks[/:fork]?workspace= — the forks side by side, or what keeping one changes.
  router.get(['/forks', '/forks/:fork([0-9a-f]{8})'], handled(async (req, res) => {
    const project = encodeURIComponent(madeWorkspaceDir(req.query.workspace));
    await pass(res, 'GET', `/forks${req.params.fork ? `/${req.params.fork}` : ''}?project=${project}`);
  }));

  // POST /api/agent-chat/forks/keep, /back or /remove, and /jobs/make { workspace, … }
  router.post(['/:part(forks)/:what(keep|back|remove)', '/:part(jobs)/:what(make)'], handled(async (req, res) => {
    const { workspace, ...given } = req.body as Record<string, unknown>;
    const { part, what } = req.params;
    await pass(res, 'POST', `/${part}/${what}`, { ...given, project: madeWorkspaceDir(workspace) });
  }));

  // GET /api/agent-chat/jobs/:job?workspace= — the zip file to take to the other computer.
  router.get('/jobs/:job([0-9a-f]{8})', handled(async (req, res) => {
    const file = path.join(madeWorkspaceDir(req.query.workspace), '.nailong', 'jobs', req.params.job, 'job.zip');
    if (!fs.existsSync(file)) {
      res.status(404).json({ error: 'There is no such job.' });
      return;
    }
    res.download(file, `job-${req.params.job}.zip`, { dotfiles: 'allow' });
  }));

  // POST /api/agent-chat/jobs/back?workspace= — the result zip, as the body.
  router.post('/jobs/back', raw({ type: 'application/zip', limit: '500mb' }), handled(async (req, res) => {
    if (!Buffer.isBuffer(req.body)) throw new Error('Send the result as a zip file.');
    const file = path.join(os.tmpdir(), `nailong-result-${randomUUID()}.zip`);
    try {
      fs.writeFileSync(file, req.body);
      await pass(res, 'POST', '/jobs/back', { file, project: madeWorkspaceDir(req.query.workspace) });
    } finally {
      fs.rmSync(file, { force: true });
    }
  }));

  // POST /api/agent-chat/search { find, workspaces } — words in every chat of these folders.
  router.post('/search', handled(async (req, res) => {
    const { find, workspaces } = req.body as { find: string; workspaces: string[] };
    const folders: Record<string, string> = {};
    for (const key of workspaces) {
      try {
        folders[key] = workspaceDir(key);
      } catch {
        // A project that was taken off the list has nothing to find.
      }
    }
    await pass(res, 'POST', '/search', { find, folders });
  }));

  // GET /api/agent-chat/settings/:part?workspace= — what the settings page shows of one part.
  router.get('/settings/:part([a-z]+)', handled(async (req, res) => {
    const asked = new URLSearchParams({ project: madeWorkspaceDir(req.query.workspace) });
    if (typeof req.query.name === 'string') asked.set('name', req.query.name);
    await pass(res, 'GET', `/settings/${req.params.part}?${asked}`);
  }));

  // POST /api/agent-chat/settings/:what { workspace, … } — change one thing. Keys go to the
  // credential store of the computer, and no answer holds one.
  router.post('/settings/:what([a-z-]+)', handled(async (req, res) => {
    const { workspace, ...given } = req.body as Record<string, unknown>;
    await pass(res, 'POST', `/settings/${req.params.what}`, { ...given, project: madeWorkspaceDir(workspace) });
  }));

  // GET /api/agent-chat/chats/:id/events?after= — server-sent events.
  router.get('/chats/:id/events', handled(async (req, res) => {
    if (!CHAT.test(req.params.id)) throw new Error('not a chat');
    const { url, token } = await engine.address();
    const gone = new AbortController();
    res.on('close', () => gone.abort());
    const after = Number(req.headers['last-event-id'] ?? req.query.after ?? 0) || 0;
    const stream = await fetch(`${url}/chats/${req.params.id}/events?after=${after}`, {
      headers: { Authorization: `Bearer ${token}` },
      signal: gone.signal,
    });
    if (!stream.ok || !stream.body) {
      res.status(stream.status).json(await stream.json());
      return;
    }
    res.writeHead(200, {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache, no-transform',
      Connection: 'keep-alive',
    });
    try {
      for await (const chunk of stream.body) res.write(chunk);
    } catch (err) {
      if (!gone.signal.aborted) throw err;
    }
    res.end();
  }));

  // Everything else a chat can be asked, as tools/flow_agent/server.py lists it.
  router.all(['/chats/:id', '/chats/:id/:what'], handled(async (req, res) => {
    const { id, what } = req.params as { id: string; what?: string };
    if (!CHAT.test(id) || (what !== undefined && !/^[a-z]+$/.test(what))) {
      res.status(404).json({ error: 'There is no such chat.' });
      return;
    }
    const query = new URL(req.url, 'http://here').search;
    const body = req.method === 'GET' ? undefined : req.body ?? {};
    await pass(res, req.method, `/chats/${id}${what ? `/${what}` : ''}${query}`, body);
  }));

  return router;
}
