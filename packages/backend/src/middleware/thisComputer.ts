import { isIP } from 'net';
import type { IncomingMessage } from 'http';
import type { NextFunction, Request, Response } from 'express';
import { ConfigManager } from '../config/ConfigManager';

const HERE = new Set(['127.0.0.1', '::1', '::ffff:127.0.0.1', 'localhost']);

const all = (header: string | string[] | undefined): string[] =>
  [header ?? []].flat().join(',').split(',').map((part) => part.trim()).filter(Boolean);

function hostname(host: string): string {
  if (isIP(host)) return host;
  return host.replace(/:\d+$/, '').replace(/^\[|\]$/g, '').toLowerCase();
}

/**
 * Whether a request comes from the page of this platform on this computer. A chat and a terminal
 * run commands here, so another computer, or another site open in the browser, must not reach them.
 * The page server passes requests on and says in x-forwarded-* where they came from.
 */
export function isFromThisComputer(req: IncomingMessage): boolean {
  const { headers } = req;
  const senders = [req.socket.remoteAddress ?? '', ...all(headers['x-forwarded-for'])];
  const names = [headers.host ?? '', ...all(headers['x-forwarded-host'])];
  if (![...senders, ...names].every((name) => HERE.has(hostname(name)))) return false;
  if (!headers.origin) return true;
  try {
    const page = ConfigManager.getInstance().get().server.frontendUrl;
    return new URL(headers.origin).origin === new URL(page).origin;
  } catch {
    return false;
  }
}

export function onlyThisComputer(req: Request, res: Response, next: NextFunction): void {
  if (isFromThisComputer(req)) return next();
  res.status(403).json({ error: 'The agent can only be used from the page on this computer.' });
}
