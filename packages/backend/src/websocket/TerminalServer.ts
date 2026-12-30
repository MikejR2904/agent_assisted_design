import { WebSocketServer as WSS } from 'ws';
import http from 'http';
import { spawn } from 'node-pty'; 
import os from 'os';
import { isFromThisComputer } from '../middleware/thisComputer';
import { madeWorkspaceDir } from '../services/workspaceDirs';

export function createTerminalServer(server: http.Server) {
  const wss = new WSS({ server, path: '/terminal' });

  wss.on('connection', (ws, req) => {
    // A terminal is a shell on this computer. Browsers let any site open a WebSocket, so ask who it is.
    if (!isFromThisComputer(req)) {
      ws.close(1008, 'only from the page on this computer');
      return;
    }
    const asked = new URL(req.url!, `http://${req.headers.host}`).searchParams;
    const sessionId = asked.get('sessionId');
    if (!sessionId) {
      ws.close(1008, 'sessionId required');
      return;
    }

    // Spawn a shell (bash)
    let shell: string;
    if (os.platform() === "win32") { // Windows: use cmd.exe or powershell.exe
      shell = process.env.ComSpec || "cmd.exe";
    } else { // Unix-like: use SHELL or fallback to bash
      shell = process.env.SHELL || "/bin/bash";
    }

    let targetCwd: string;
    try {
      targetCwd = madeWorkspaceDir(asked.get('workspace'));
    } catch (err) {
      ws.close(1008, (err as Error).message);
      return;
    }

    const pty = spawn(shell, [], {
      name: 'xterm-color',
      cols: 80,
      rows: 30,
      cwd: targetCwd, // or per session
      env: process.env,
    });

    pty.onData((data) => {
      ws.send(data);
    });

    ws.on('message', (message) => {
      pty.write(message.toString());
    });

    ws.on('close', () => {
      pty.kill();
    });
  });
}