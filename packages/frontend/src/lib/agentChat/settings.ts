import { askEngine } from './api';

export interface Service {
  name: string;
  provider: string;
  base_url: string;
  address: string;
  api_key_env: string;
  allow_insecure_http: boolean;
  /** On this computer, so nothing leaves it. */
  here: boolean;
  key: 'none' | 'saved' | 'environment' | 'missing';
  models: string[];
}

export interface Preset {
  label: string;
  name: string;
  provider: string;
  base_url: string;
  api_key_env: string;
  here: boolean;
}

export type Price = Record<'input_per_million' | 'cached_input_per_million' | 'output_per_million', number>;

export interface Offer {
  model: string;
  price: Price | null;
}

export interface AgentSettings {
  file: string;
  problem: string;
  service: string;
  model: string;
  small_model: string;
  fallback_models: string[];
  services: Service[];
  presets: Preset[];
  prices: Record<string, Price>;
  work: Record<string, number | boolean | string | null>;
  rules: Array<{ action: string; tool: string; pattern: string }>;
  approved: Array<{ tool: string; match: string }>;
  git: Record<'commit' | 'push', 'ask' | 'never'>;
  keys_kept_in: string;
  /** The file of this folder, which counts before the settings of the person. */
  here: { file: string; model: string; ignored: string[] };
}

export type HelperPlace = 'everywhere' | 'here' | 'claude everywhere' | 'claude here' | 'settings';

export interface Helper {
  name: string;
  place: HelperPlace;
  file: string;
  problem: string;
  /** False when another helper with this name comes before it. */
  counts: boolean;
  description?: string;
  instructions?: string;
  tools?: 'read-only' | 'edit' | 'all';
  model?: string;
  steps?: number | null;
}

export interface Memory {
  pins: Array<{ id: string; scope: string; text: string }>;
  files: Array<{ path: string; from: string; characters: number }>;
  findings: Array<{ id: string; topic: string; claim: string; status: string; stale: boolean; conflicts_with: string[]; withdrawn_because?: string }>;
  notes: Array<{ title: string; text: string }>;
  wiki: Array<{ name: string; stale: boolean }>;
  sources: string[];
}

export interface Lesson {
  id: string;
  from: 'chat' | 'chip';
  about: string;
  status: string;
  cause: string;
  signs: string;
  do: string;
  limits: string;
  why: string;
  cases: string[];
  used: number;
  held: number;
  failed: number;
  digest: string;
}

/** Something taken for granted, by an agent of a chat or by the specification. */
export interface Assumed {
  id: string;
  from: 'chat' | 'specification';
  text: string;
  kind: string;
  status: 'open' | 'held' | 'broken' | 'accepted' | 'dropped';
  wrong_if: string;
  /** What to do when it is wrong, and when to look at it again. Only the specification says so. */
  if_wrong?: string;
  look_again?: string;
  why: string;
  by: string;
  found_by: string;
  rests_on_it: string[];
  /** How likely it is wrong by the record of its kind, and the minutes at risk and for a test. */
  chance?: number;
  lost?: number;
  test?: number;
}

export interface Learning {
  assumptions: Assumed[];
  /** Counts are [wrong, tested]. */
  kinds: {
    rows: Array<{ kind: string; here: [number, number]; elsewhere: [number, number]; chance: number }>;
    carries_over: number;
  };
  chip: boolean;
  lessons: Lesson[];
  errors: Array<{ id: string; text: string; cause: string; repaired: boolean; note: string }>;
  decisions: Array<{ id: string; question: string; default: string; status: string }>;
  /** Files of what was learned that something else changed. Nothing in them is used. */
  changed: Array<{ file: string; what: string; why: string }>;
  /** Why the decisions of the specification cannot be shown, if they cannot. */
  unread: string;
  skills: Array<{ name: string; gate: string; status: string; description: string }>;
}

export interface Counted {
  turns: number;
  finished: number;
  seconds: number;
  calls: number;
  steps: number;
  failed: number;
  allowed: number;
  declined: number;
  unpriced: number;
  small: number;
  input_tokens: number;
  output_tokens: number;
  usd: string;
}

export interface Usage {
  chats: number;
  total: Counted;
  models: Array<Counted & { name: string }>;
  days: Array<Counted & { day: string }>;
  chip: Array<{ name: string; value: number | null; of: string }>;
}

export interface Schedule {
  id: string;
  when: string;
  prompt: string;
  mode: string;
  usd: number;
  last_run: string | null;
  enabled: boolean;
  runs: Array<{ at: string; chat: string; state: string }>;
}

export type Place = 'here' | 'everywhere';

export interface AddedTool {
  name: string;
  place: Place;
  file: string;
  /** New and changed ones wait for the person, like the ones that are off. */
  state: 'on' | 'off' | 'new' | 'changed';
  digest: string;
  code: string;
  tools: Array<{ name: string; about: string; arguments: Array<{ name: string; type: string }> }>;
  /** The folders it says it writes to, or null when it does not say. */
  writes: string[] | null;
  problem: string;
}

export interface Hook {
  number: number;
  event: string;
  command: string;
  tool?: string;
  matcher?: string;
  on_failure?: 'block' | 'warn';
  timeout_seconds?: number;
  enabled?: boolean;
}

export interface Server {
  name: string;
  line: string;
  writes: string[] | null;
  allow_tools: string[];
  variables: string[];
  on: boolean;
  file: string;
}

export interface Extensions {
  problem: string;
  chip: boolean;
  file: string;
  tools: AddedTool[];
  hooks: Hook[];
  events: string[];
  servers: Server[];
  skills: Array<{ name: string; about: string; from: string; status: string; on: boolean }>;
  packs: Array<{ name: string; pages: number; there: number }>;
  work: AgentSettings['work'];
}

/** What a try changed in the copy. ``fits`` is false where the gates would put it back. */
export type Tried = Array<{ path: string; how: string; fits: boolean }>;

export interface SettingsParts {
  extensions: Extensions;
  schedules: { schedules: Schedule[]; modes: string[]; minutes: number };
  models: AgentSettings;
  work: AgentSettings;
  git: AgentSettings;
  agents: { helpers: Helper[] };
  memory: Memory;
  learning: Learning;
  usage: Usage;
}

export const settingsApi = {
  part: <Part extends keyof SettingsParts>(part: Part, workspace: string): Promise<SettingsParts[Part]> =>
    askEngine('GET', `/settings/${part}?workspace=${encodeURIComponent(workspace)}`),
  offers: async (workspace: string, name: string): Promise<Offer[]> =>
    (await askEngine<{ models: Offer[] }>(
      'GET', `/settings/offers?workspace=${encodeURIComponent(workspace)}&name=${encodeURIComponent(name)}`,
    )).models,
  change: (what: string, workspace: string, given: object): Promise<void> =>
    askEngine('POST', `/settings/${what}`, { ...given, workspace }),
  tryTool: (workspace: string, given: object): Promise<{ status: string; output: string; files: Tried }> =>
    askEngine('POST', '/settings/try-tool', { ...given, workspace }),
  tryHook: (workspace: string, given: object): Promise<{ ran: boolean; blocks: boolean; output: string; files: Tried }> =>
    askEngine('POST', '/settings/try-hook', { ...given, workspace }),
  tryServer: async (workspace: string, name: string): Promise<Array<{ name: string; description: string }>> =>
    (await askEngine<{ tools: Array<{ name: string; description: string }> }>('POST', '/settings/try-server', { name, workspace })).tools,
};

/** The service of SERVICE:MODEL and the rest. Names of models can hold a colon too. */
export function splitModel(reference: string, services: Service[]): { service: string; model: string } {
  const at = reference.indexOf(':');
  const service = at > 0 ? reference.slice(0, at) : '';
  return services.some((item) => item.name === service)
    ? { service, model: reference.slice(at + 1) }
    : { service: '', model: reference };
}

export function priceOf(price: Price | null | undefined): string {
  if (!price) return 'Price unknown';
  if (price.input_per_million === 0 && price.output_per_million === 0) return 'Free';
  return `$${price.input_per_million} in, $${price.output_per_million} out for a million tokens`;
}
