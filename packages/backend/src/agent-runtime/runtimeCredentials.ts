import { AppError } from '../errors/AppError';
import { ErrorCategory } from '../errors/ErrorTypes';

/**
 * The Python runtime separates the credential that runs and steers work (host) from the one that
 * records approval decisions (approver). The backend holds both secrets and chooses per call, so
 * a leaked host credential cannot approve what it started, and the approver credential is only
 * ever presented for a decision a signed-in person made.
 */
export const HOST_TOKEN_VARIABLE = 'AGENT_RUNTIME_AUTH_TOKEN';
export const APPROVER_TOKEN_VARIABLE = 'AGENT_RUNTIME_APPROVER_TOKEN';

export interface PythonAgentRuntimeCredentials {
  readonly hostToken?: string;
  readonly approverToken?: string;
}

export function runtimeCredentialsFromEnvironment(
  environment: Readonly<Record<string, string | undefined>> = process.env,
): PythonAgentRuntimeCredentials {
  const hostToken = nonEmpty(environment[HOST_TOKEN_VARIABLE]);
  const approverToken = nonEmpty(environment[APPROVER_TOKEN_VARIABLE]);
  assertDistinct(hostToken, approverToken);
  return {
    ...(hostToken === undefined ? {} : { hostToken }),
    ...(approverToken === undefined ? {} : { approverToken }),
  };
}

export function assertDistinct(hostToken: string | undefined, approverToken: string | undefined): void {
  if (hostToken !== undefined && approverToken !== undefined && hostToken === approverToken) {
    throw new AppError(
      `${APPROVER_TOKEN_VARIABLE} must differ from ${HOST_TOKEN_VARIABLE}: one secret cannot `
        + 'separate the party that runs work from the party that approves it.',
      ErrorCategory.CONFIG,
      false,
      'The agent runtime credentials are misconfigured.',
    );
  }
}

function nonEmpty(value: string | undefined): string | undefined {
  const trimmed = value?.trim();
  return trimmed === undefined || trimmed === '' ? undefined : trimmed;
}
