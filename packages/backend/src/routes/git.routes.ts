import { Router } from 'express';
import { GitService } from '../services/GitService';
import type { AskSmall } from '../agent-chat/smallTask';
import { onlyThisComputer } from '../middleware/thisComputer';
import { logger } from '../utils/logger';
import { workspaceDir } from '../services/workspaceDirs';

function gitServiceFor(condition?: string): GitService {
  return new GitService(workspaceDir(condition));
}

const COMMIT_STYLES: Record<string, string> = {
  conventional: 'a single-line, conventional-commit-style message (under 72 characters, imperative mood)',
  plain: 'a single-line message in plain words that says what changed (under 72 characters, imperative mood)',
};

export function gitRouter(askSmall: AskSmall): Router {
  const router = Router();

  // GET /api/git/about?condition= — the branch, the remotes, and in whose name commits are made.
  router.get('/about', async (req, res) => {
    try {
      const git = gitServiceFor(req.query.condition as string);
      res.json({ repository: await git.about() });
    } catch (err) {
      logger.error('Git about error', { err: (err as Error).message });
      res.status(500).json({ error: (err as Error).message });
    }
  });

  // POST /api/git/identity { condition, name, email } — for this folder only.
  router.post('/identity', onlyThisComputer, async (req, res) => {
    try {
      const { condition, name, email } = req.body as { condition?: string; name?: unknown; email?: unknown };
      const good = (value: unknown): value is string => typeof value === 'string' && /^[^\r\n<>]+$/.test(value.trim());
      if (!good(name) || !good(email) || !email.includes('@')) {
        return res.status(400).json({ error: 'a name and an email address are needed' });
      }
      const git = gitServiceFor(condition);
      await git.ensureRepo();
      await git.setIdentity(name.trim(), email.trim());
      res.json({ repository: await git.about() });
    } catch (err) {
      logger.error('Git identity error', { err: (err as Error).message });
      res.status(500).json({ error: (err as Error).message });
    }
  });

  // GET /api/git/status?condition=
  router.get('/status', async (req, res) => {
    try {
      const git = gitServiceFor(req.query.condition as string);
      await git.ensureRepo();
      const entries = await git.status();
      res.json({ entries });
    } catch (err) {
      logger.error('Git status error', { err: (err as Error).message });
      res.status(500).json({ error: (err as Error).message });
    }
  });

  // GET /api/git/diff?condition=&path=&staged=
  router.get('/diff', async (req, res) => {
    try {
      const filePath = req.query.path as string;
      if (!filePath) return res.status(400).json({ error: 'path required' });
      const git = gitServiceFor(req.query.condition as string);
      await git.ensureRepo();
      const diff = await git.diff(filePath, req.query.staged === 'true');
      res.json({ diff });
    } catch (err) {
      logger.error('Git diff error', { err: (err as Error).message });
      res.status(500).json({ error: (err as Error).message });
    }
  });

  // GET /api/git/show?condition=&path=&ref=HEAD — file content at a ref, for the diff viewer.
  router.get('/show', async (req, res) => {
    try {
      const filePath = req.query.path as string;
      if (!filePath) return res.status(400).json({ error: 'path required' });
      const git = gitServiceFor(req.query.condition as string);
      await git.ensureRepo();
      const content = await git.showFile(filePath, (req.query.ref as string) || 'HEAD');
      res.json({ content });
    } catch (err) {
      logger.error('Git show error', { err: (err as Error).message });
      res.status(500).json({ error: (err as Error).message });
    }
  });

  // GET /api/git/log?condition=&path=
  router.get('/log', async (req, res) => {
    try {
      const git = gitServiceFor(req.query.condition as string);
      await git.ensureRepo();
      const entries = await git.log(req.query.path as string | undefined).catch(() => []);
      res.json({ entries });
    } catch (err) {
      logger.error('Git log error', { err: (err as Error).message });
      res.status(500).json({ error: (err as Error).message });
    }
  });

  // GET /api/git/blame?condition=&path=
  router.get('/blame', async (req, res) => {
    try {
      const filePath = req.query.path as string;
      if (!filePath) return res.status(400).json({ error: 'path required' });
      const git = gitServiceFor(req.query.condition as string);
      await git.ensureRepo();
      const lines = await git.blame(filePath).catch(() => []);
      res.json({ lines });
    } catch (err) {
      logger.error('Git blame error', { err: (err as Error).message });
      res.status(500).json({ error: (err as Error).message });
    }
  });

  // POST /api/git/stage { condition, paths[] }
  router.post('/stage', async (req, res) => {
    try {
      const { condition, paths: filePaths } = req.body as { condition?: string; paths: string[] };
      if (!filePaths?.length) return res.status(400).json({ error: 'paths required' });
      const git = gitServiceFor(condition);
      await git.ensureRepo();
      await git.stage(filePaths);
      res.json({ success: true });
    } catch (err) {
      logger.error('Git stage error', { err: (err as Error).message });
      res.status(500).json({ error: (err as Error).message });
    }
  });

  // POST /api/git/unstage { condition, paths[] }
  router.post('/unstage', async (req, res) => {
    try {
      const { condition, paths: filePaths } = req.body as { condition?: string; paths: string[] };
      if (!filePaths?.length) return res.status(400).json({ error: 'paths required' });
      const git = gitServiceFor(condition);
      await git.ensureRepo();
      await git.unstage(filePaths);
      res.json({ success: true });
    } catch (err) {
      logger.error('Git unstage error', { err: (err as Error).message });
      res.status(500).json({ error: (err as Error).message });
    }
  });

  // POST /api/git/commit { condition, message }
  router.post('/commit', async (req, res) => {
    try {
      const { condition, message } = req.body as { condition?: string; message: string };
      if (!message?.trim()) return res.status(400).json({ error: 'message required' });
      const git = gitServiceFor(condition);
      await git.ensureRepo();
      const result = await git.commit(message.trim());
      res.json(result);
    } catch (err) {
      logger.error('Git commit error', { err: (err as Error).message });
      res.status(500).json({ error: (err as Error).message });
    }
  });

  // POST /api/git/commit-message { condition } — AI-assisted; returns a suggestion,
  // does not commit. The small model of the settings writes it.
  router.post('/commit-message', onlyThisComputer, async (req, res) => {
    try {
      const { condition, style } = req.body as { condition?: string; style?: string };
      const git = gitServiceFor(condition);
      await git.ensureRepo();
      const diff = await git.diffStagedSummary();
      if (!diff.trim()) {
        return res.status(400).json({ error: 'No staged changes to summarize' });
      }
      const truncated = diff.length > 20_000 ? diff.slice(0, 20_000) + '\n[DIFF TRUNCATED]' : diff;
      const systemPrompt = 'You are a git commit message generator. Given a staged diff, respond with ' +
        `ONLY ${COMMIT_STYLES[style ?? ''] ?? COMMIT_STYLES.conventional}. ` +
        'No explanation, no quotes, no markdown.';
      const message = await askSmall({ kind: 'commit message', instructions: systemPrompt, text: truncated, workspace: condition });
      res.json({ message: message.trim().split('\n')[0] });
    } catch (err) {
      logger.error('Commit message generation error', { err: (err as Error).message });
      res.status(500).json({ error: (err as Error).message });
    }
  });

  return router;
}
