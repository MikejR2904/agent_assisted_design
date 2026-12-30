import { beforeEach, describe, expect, it, vi } from 'vitest';
import { PythonAgentRuntimeClient } from '../../src/agent-runtime/PythonAgentRuntimeClient';
import { runtimeCredentialsFromEnvironment } from '../../src/agent-runtime/runtimeCredentials';
import { AppError } from '../../src/errors/AppError';
import { ErrorCategory } from '../../src/errors/ErrorTypes';

const captured = vi.hoisted(() => ({
  transports: [] as Array<{ url: URL; options: unknown }>,
  calls: [] as Array<{ name: string; arguments: Record<string, unknown> }>,
  reply: { ok: true } as Record<string, unknown>,
}));

vi.mock('@modelcontextprotocol/sdk/client/streamableHttp.js', () => ({
  StreamableHTTPClientTransport: class {
    constructor(url: URL, options?: unknown) {
      captured.transports.push({ url, options });
    }

    close(): Promise<void> {
      return Promise.resolve();
    }
  },
}));

vi.mock('@modelcontextprotocol/sdk/client/index.js', () => ({
  Client: class {
    connect(): Promise<void> {
      return Promise.resolve();
    }

    listTools(): Promise<{ tools: Array<{ name: string }> }> {
      return Promise.resolve({ tools: [{ name: 'get_run_state' }] });
    }

    callTool(request: { name: string; arguments: Record<string, unknown> }): Promise<unknown> {
      captured.calls.push(request);
      return Promise.resolve({ structuredContent: captured.reply });
    }
  },
}));

const HOST = 'h'.repeat(32);
const APPROVER = 'a'.repeat(32);
const ENDPOINT = 'http://127.0.0.1:8001/mcp';

function authorizationOf(index: number): string | undefined {
  const options = captured.transports[index]?.options as
    | { requestInit?: { headers?: Record<string, string> } }
    | undefined;
  return options?.requestInit?.headers?.Authorization;
}

function clientWith(tokens: { hostToken?: string; approverToken?: string }): PythonAgentRuntimeClient {
  return new PythonAgentRuntimeClient({ mcpUrl: ENDPOINT, ...tokens });
}

beforeEach(() => {
  captured.transports.length = 0;
  captured.calls.length = 0;
  captured.reply = { ok: true };
});

describe('runtimeCredentialsFromEnvironment', () => {
  it('reads both secrets and ignores blank values', () => {
    expect(runtimeCredentialsFromEnvironment({
      AGENT_RUNTIME_AUTH_TOKEN: ` ${HOST} `,
      AGENT_RUNTIME_APPROVER_TOKEN: '   ',
    })).toEqual({ hostToken: HOST });
    expect(runtimeCredentialsFromEnvironment({
      AGENT_RUNTIME_AUTH_TOKEN: HOST,
      AGENT_RUNTIME_APPROVER_TOKEN: APPROVER,
    })).toEqual({ hostToken: HOST, approverToken: APPROVER });
  });

  it('refuses one secret for both roles without repeating it', () => {
    let failure: unknown;
    try {
      runtimeCredentialsFromEnvironment({
        AGENT_RUNTIME_AUTH_TOKEN: HOST,
        AGENT_RUNTIME_APPROVER_TOKEN: HOST,
      });
    } catch (error) {
      failure = error;
    }
    expect(failure).toBeInstanceOf(AppError);
    expect((failure as AppError).category).toBe(ErrorCategory.CONFIG);
    expect((failure as AppError).message).toContain('AGENT_RUNTIME_APPROVER_TOKEN must differ');
    expect((failure as AppError).message).not.toContain(HOST);
  });
});

describe('PythonAgentRuntimeClient credentials', () => {
  it('presents the host credential for reads and work', async () => {
    const client = clientWith({ hostToken: HOST, approverToken: APPROVER });
    await client.getControllerState('controller-1');
    await client.listTools();
    expect(captured.transports.map((_, index) => authorizationOf(index))).toEqual([
      `Bearer ${HOST}`,
      `Bearer ${HOST}`,
    ]);
  });

  it('presents the approver credential, the binding and an issue time for a decision', async () => {
    const client = clientWith({ hostToken: HOST, approverToken: APPROVER });
    const before = Date.now();
    await client.approveControllerPlan(
      'controller-1',
      true,
      { hash: 'plan-digest', approverLabel: 'user-7' },
      'reviewed',
    );
    expect(authorizationOf(0)).toBe(`Bearer ${APPROVER}`);
    expect(captured.calls).toHaveLength(1);
    const sent = captured.calls[0];
    expect(sent.name).toBe('approve_controller_plan');
    expect(sent.arguments).toMatchObject({
      controller_id: 'controller-1',
      approved: true,
      reason: 'reviewed',
      plan_hash: 'plan-digest',
      approver_label: 'user-7',
    });
    const issued = Date.parse(String(sent.arguments.issued_at_utc));
    expect(issued).toBeGreaterThanOrEqual(before);
    expect(issued).toBeLessThanOrEqual(Date.now());
  });

  it('names the digest each decision is bound to', async () => {
    const client = clientWith({ hostToken: HOST, approverToken: APPROVER });
    const binding = { hash: 'digest' };
    await client.submitApproval('run-1', 'approval-1', true, binding);
    await client.approveOrchestration('orchestration-1', false, binding);
    await client.recordHumanProjectDecision('project-1', 'd1', 'use X', 'locked', 'ev-1', binding);
    await client.grantElasticCapacity('controller-1', 'room', binding, { maxElasticDepth: 2 });
    expect(captured.calls.map((call) => [
      call.name,
      Object.keys(call.arguments).filter((key) => key.endsWith('_hash')),
    ])).toEqual([
      ['submit_approval', ['request_hash']],
      ['approve_orchestration', ['plan_hash']],
      ['record_human_project_decision', ['state_hash']],
      ['grant_elastic_capacity', ['run_hash']],
    ]);
    expect(captured.transports.every((_, index) => authorizationOf(index) === `Bearer ${APPROVER}`))
      .toBe(true);
  });

  it('falls back to the host credential when no approver credential is configured', async () => {
    const client = clientWith({ hostToken: HOST });
    await client.submitApproval('run-1', 'approval-1', true, { hash: 'digest' });
    expect(authorizationOf(0)).toBe(`Bearer ${HOST}`);
  });

  it('sends no Authorization header when it holds no secret', async () => {
    const client = clientWith({});
    await client.getRunState('run-1');
    expect(authorizationOf(0)).toBeUndefined();
  });

  it('refuses a decision without a digest before any request leaves', async () => {
    const client = clientWith({ hostToken: HOST, approverToken: APPROVER });
    await expect(client.approveControllerPlan('controller-1', true, { hash: '  ' }))
      .rejects.toMatchObject({ category: ErrorCategory.VALIDATION });
    expect(captured.calls).toHaveLength(0);
  });

  it('turns a credential refusal into a 403-class error naming the tool', async () => {
    captured.reply = {
      ok: false,
      errors: [{ message: 'Tool "approve_controller_plan" is disabled.', type: 'ApprovalsDisabled' }],
    };
    const client = clientWith({ hostToken: HOST });
    await expect(client.approveControllerPlan('controller-1', true, { hash: 'digest' }))
      .rejects.toMatchObject({
        category: ErrorCategory.AUTHORIZATION,
        message: expect.stringContaining('approve_controller_plan'),
      });
  });

  it('turns a stale or expired decision into a validation error', async () => {
    for (const type of ['ApprovalStale', 'ApprovalExpired', 'ApprovalBindingRequired']) {
      captured.reply = { ok: false, errors: [{ message: 'not applied', type }] };
      const client = clientWith({ hostToken: HOST, approverToken: APPROVER });
      await expect(client.approveControllerPlan('controller-1', true, { hash: 'digest' }))
        .rejects.toMatchObject({ category: ErrorCategory.VALIDATION });
    }
  });

  it('keeps ordinary runtime failures as data for the caller', async () => {
    captured.reply = { ok: false, errors: [{ message: 'unknown run', type: 'ValueError' }] };
    const client = clientWith({ hostToken: HOST });
    await expect(client.getRunState('run-404')).resolves.toMatchObject({ ok: false });
  });

  it('refuses one secret for both roles', () => {
    expect(() => clientWith({ hostToken: HOST, approverToken: HOST })).toThrow(AppError);
  });
});
