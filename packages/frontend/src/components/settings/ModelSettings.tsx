'use client';

import { useState } from 'react';
import { useSettings } from '@/hooks/useSettings';
import { priceOf, settingsApi, splitModel, type AgentSettings, type Offer, type Preset, type Service } from '@/lib/agentChat/settings';
import { CARD, FIELD, FORM, Group, MAIN, Page, PLAIN, QUIET, Row } from './controls';
import { ModelChoice } from './ModelChoice';

const KEYS: Record<Service['key'], string> = {
  none: 'needs no key',
  saved: 'key saved',
  environment: 'key from the environment of this computer',
  missing: 'no key yet',
};

/** Where models are asked, with which key, and which model does what. */
export function ModelSettings({ workspace }: { workspace: string }) {
  const { data, problem, change } = useSettings('models', workspace);
  const [offers, setOffers] = useState<Record<string, Offer[]>>({});
  const [adding, setAdding] = useState(false);

  const priceFor = (reference: string, services: Service[]) => {
    const { service, model } = splitModel(reference, services);
    const price = offers[service]?.find((offer) => offer.model === model)?.price;
    return price ? { [model]: price } : {};
  };
  const use = (settings: AgentSettings, given: Record<string, string | string[]>) => {
    const named = Object.values(given).flat().filter(Boolean);
    void change('use', { ...given, prices: Object.assign({}, ...named.map((item) => priceFor(item, settings.services))) });
  };

  /** Models can be chosen before their service was asked for its prices, so those are added now. */
  const listed = (settings: AgentSettings, service: string, found: Offer[]) => {
    setOffers((all) => ({ ...all, [service]: found }));
    const used = [`${settings.service}:${settings.model}`, settings.small_model, ...settings.fallback_models]
      .map((item) => splitModel(item, settings.services))
      .filter((item) => item.service === service && !settings.prices[item.model]);
    const prices = Object.fromEntries(found
      .filter((offer) => offer.price && used.some((item) => item.model === offer.model))
      .map((offer) => [offer.model, offer.price]));
    if (Object.keys(prices).length > 0) void change('use', { prices });
  };

  return (
    <Page
      title="Models"
      about="The same settings as the nailong command. One key of a service serves the chats, the agents, the editor and commit messages."
      problem={problem || data?.problem}
      loading={!data}
    >
      {data && (
        <>
          {data.here.file && (
            <p className={CARD}>
              This folder has settings of its own, which come first: {data.here.file}. Chats here use {data.here.model || 'no model'}.
              {data.here.ignored.length > 0 && ` Left out, because you have not trusted them: ${data.here.ignored.join(', ')}.`}
            </p>
          )}
          {data.services.length > 0 && (
            <Group title="Which model does what">
              <Row label="Chats" about={data.model ? priceOf(data.prices[data.model]) : 'Choose one to start'}>
                <ModelChoice label="Chats" value={data.model && `${data.service}:${data.model}`} services={data.services} offers={offers} onChoose={(model) => use(data, { model })} />
              </Row>
              <Row label="Small tasks" about="Commit messages, help in the editor, notes about turns">
                <ModelChoice label="Small tasks" value={data.small_model} services={data.services} offers={offers} none="As the chats" onChoose={(small_model) => use(data, { small_model })} />
              </Row>
              {[...data.fallback_models, ''].map((model, index) => (
                <Row key={`${index}-${model}`} label={index === 0 ? 'When the model does not answer' : 'And then'} about={index === 0 ? 'Asked in this order' : undefined}>
                  <ModelChoice
                    label={`Replacement ${index + 1}`}
                    value={model}
                    services={data.services}
                    offers={offers}
                    none="No other model"
                    onChoose={(next) => {
                      const models = [...data.fallback_models];
                      models.splice(index, 1, ...(next ? [next] : []));
                      use(data, { fallback_models: models });
                    }}
                  />
                </Row>
              ))}
            </Group>
          )}
          <Group
            title="Services"
            about={`Keys are kept in the credential store of this computer (${data.keys_kept_in}), never in a file.`}
            action={!adding && <button onClick={() => setAdding(true)} className={QUIET}>Add a service</button>}
          >
            {(adding || data.services.length === 0) && (
              <ServiceForm
                presets={data.presets.filter((preset) => !data.services.some((item) => item.name === preset.name))}
                onSave={async (given) => { if (await change('service', given)) setAdding(false); }}
                onCancel={() => setAdding(false)}
              />
            )}
            {data.services.map((service) => (
              <ServiceCard
                key={service.name}
                service={service}
                workspace={workspace}
                offers={offers[service.name]}
                onOffers={(found) => listed(data, service.name, found)}
                change={change}
              />
            ))}
          </Group>
          <p className="break-all text-xs text-gray-500">Saved in {data.file}</p>
        </>
      )}
    </Page>
  );
}

function ServiceCard({ service, workspace, offers, onOffers, change }: {
  service: Service;
  workspace: string;
  offers: Offer[] | undefined;
  onOffers: (offers: Offer[]) => void;
  change: (what: string, given: object) => Promise<boolean>;
}) {
  const [typing, setTyping] = useState(false);
  const [key, setKey] = useState('');
  const [state, setState] = useState('');
  const list = async () => {
    setState('Asking');
    try {
      const found = await settingsApi.offers(workspace, service.name);
      onOffers(found);
      setState(`It answers and offers ${found.length} model${found.length === 1 ? '' : 's'}. They are in the lists above.`);
    } catch (err) {
      setState((err as Error).message);
    }
  };
  const saveKey = async () => {
    const saved = await change('key', { name: service.name, key });
    setKey('');
    if (saved) setTyping(false);
  };
  return (
    <div className={CARD}>
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="text-gray-100">{service.name}</span>
        <span className="break-all text-gray-500">{service.address}</span>
        <span className={`ml-auto ${service.key === 'missing' ? 'text-warning' : 'text-gray-500'}`}>
          {service.here && 'on this computer, '}{KEYS[service.key]}
        </span>
      </div>
      {typing ? (
        <form onSubmit={(e) => { e.preventDefault(); void saveKey(); }} className="mt-3 flex flex-wrap items-center gap-2">
          <input autoFocus required type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} aria-label={`Key of ${service.name}`} placeholder="Paste the key" className={`min-w-[14rem] flex-1 ${FIELD}`} />
          <button className={MAIN}>Save key</button>
          <button type="button" onClick={() => { setTyping(false); setKey(''); }} className={QUIET}>Cancel</button>
        </form>
      ) : (
        <div className="mt-2 flex flex-wrap items-center gap-4">
          {service.key !== 'environment' && <button onClick={() => setTyping(true)} className={QUIET}>{service.key === 'saved' ? 'Replace the key' : 'Add a key'}</button>}
          {service.key === 'saved' && <button onClick={() => { if (window.confirm(`Remove the saved key of ${service.name} from this computer?`)) void change('forget-key', { name: service.name }); }} className={QUIET}>Remove the key</button>}
          {service.key !== 'missing' && <button onClick={() => void list()} className={QUIET}>{offers ? 'List the models again' : 'Test and list the models'}</button>}
          <button onClick={() => { if (window.confirm(`Remove the service ${service.name}? Its key stays saved.`)) void change('remove-service', { name: service.name }); }} className={`ml-auto ${QUIET}`}>Remove</button>
        </div>
      )}
      {state && <p className="mt-2 text-gray-500">{state}</p>}
    </div>
  );
}

const OWN: Preset = { label: 'Another address', name: '', provider: 'openai-compatible', base_url: '', api_key_env: '', here: false };

function ServiceForm({ presets, onSave, onCancel }: { presets: Preset[]; onSave: (given: object) => Promise<void>; onCancel: () => void }) {
  const [chosen, setChosen] = useState<Preset | null>(null);
  const [name, setName] = useState('');
  const [address, setAddress] = useState('');
  const [open, setOpen] = useState(false);
  if (!chosen) {
    return (
      <div className="flex flex-wrap gap-2">
        {[...presets, OWN].map((preset) => (
          <button key={preset.label} onClick={() => (preset === OWN ? setChosen(preset) : void onSave(preset))} className={PLAIN}>{preset.label}</button>
        ))}
        <button onClick={onCancel} className={QUIET}>Cancel</button>
      </div>
    );
  }
  return (
    <form
      onSubmit={(e) => { e.preventDefault(); void onSave({ name, provider: chosen.provider, base_url: address, allow_insecure_http: open }); }}
      className={`space-y-3 ${FORM}`}
    >
      <p className="text-gray-500">Any server that speaks the OpenAI protocol, such as vLLM on a computer of the lab.</p>
      <div className="flex flex-wrap gap-2">
        <input autoFocus required value={name} onChange={(e) => setName(e.target.value)} aria-label="Name" placeholder="Name, such as lab" className={`w-44 ${FIELD}`} />
        <input required value={address} onChange={(e) => setAddress(e.target.value)} aria-label="Address" placeholder="https://server.example/v1" className={`min-w-[14rem] flex-1 ${FIELD}`} />
      </div>
      {address.startsWith('http://') && !/^http:\/\/(localhost|127\.0\.0\.1|\[::1\])([:/]|$)/.test(address) && (
        <label className="flex items-center gap-2 text-gray-300">
          <input type="checkbox" checked={open} onChange={(e) => setOpen(e.target.checked)} className="accent-accent" />
          This is not encrypted. I trust the network between here and there.
        </label>
      )}
      <button className={MAIN}>Add</button>
      <button type="button" onClick={() => setChosen(null)} className={`ml-3 ${QUIET}`}>Back</button>
    </form>
  );
}
