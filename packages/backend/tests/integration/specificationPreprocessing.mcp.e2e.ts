import assert from 'node:assert/strict';
import { mkdir, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { PythonAgentRuntimeClient } from '../../src/agent-runtime/PythonAgentRuntimeClient.js';
import { runtimeCredentialsFromEnvironment } from '../../src/agent-runtime/runtimeCredentials.js';

const endpoint = process.env.AGENT_RUNTIME_MCP_URL ?? 'http://127.0.0.1:8011/mcp';
const specificationRoot = process.env.AGENT_SPECIFICATION_ROOT ?? '/tmp/agent-sdk-coordination-run/specifications';

async function main(): Promise<void> {
  await mkdir(join(specificationRoot, 'functional'), { recursive: true });
  await mkdir(join(specificationRoot, 'architecture'), { recursive: true });
  await writeFile(join(specificationRoot, 'functional', 'requirements.md'), '# Accumulator\nThe accumulator exposes a ready signal.\n');
  await writeFile(join(specificationRoot, 'architecture', 'clocking.txt'), 'The accumulator uses one synchronous clock domain.\n');
  await writeFile(join(specificationRoot, 'specification-manifest.yaml'), [
    'documents:',
    '  - id: REQ-FUNC-001',
    '    title: Functional requirements',
    '    format: md',
    '    path: functional/requirements.md',
    '    category: functional',
    '  - id: REQ-ARCH-001',
    '    title: Clocking architecture',
    '    format: txt',
    '    path: architecture/clocking.txt',
    '    category: architectural',
    '',
  ].join('\n'));

  const client = new PythonAgentRuntimeClient({
    mcpUrl: endpoint,
    requestTimeoutMs: 10_000,
    ...runtimeCredentialsFromEnvironment(),
  });
  const processed = await client.processSpecificationManifest();
  assert.equal(processed.ok, true);
  const trees = processed.trees as Array<Record<string, unknown>>;
  assert.equal(trees.length, 2);
  assert.deepEqual(trees.map((tree) => tree.document_id).sort(), ['REQ-ARCH-001', 'REQ-FUNC-001']);

  // eslint-disable-next-line no-console
  console.log(JSON.stringify({ endpoint, trees: trees.length }));
}

main().catch((error: unknown) => {
  // eslint-disable-next-line no-console
  console.error(error);
  process.exitCode = 1;
});
