'use client';

import { useCallback, useEffect, useState } from 'react';
import { useSettings } from '@/hooks/useSettings';
import { gitApi, type GitAbout } from '@/lib/api/client';
import { usePreferencesStore } from '@/lib/stores/preferencesStore';
import { FIELD, Group, MAIN, Page, Row } from './controls';

const MAY = { commit: 'Commit', push: 'Push to a server' } as const;

/** In whose name commits are made, how their messages sound, and what the agent may do with git. */
export function GitSettings({ workspace }: { workspace: string }) {
  const { data, problem, change } = useSettings('git', workspace);
  const [about, setAbout] = useState<GitAbout | null | undefined>(undefined);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [trouble, setTrouble] = useState('');
  const { commitStyle, setCommitStyle } = usePreferencesStore();

  const show = useCallback((found: GitAbout | null) => {
    setAbout(found);
    setName(found?.name ?? '');
    setEmail(found?.email ?? '');
    setTrouble('');
  }, []);
  useEffect(() => {
    let left = false;
    setAbout(undefined);
    gitApi.about(workspace)
      .then(({ repository }) => { if (!left) show(repository); })
      .catch((err: Error) => { if (!left) setTrouble(err.message); });
    return () => { left = true; };
  }, [workspace, show]);
  const save = () => gitApi.setIdentity(workspace, name, email)
    .then(({ repository }) => show(repository))
    .catch((err: Error) => setTrouble(err.message));
  const changed = about ? name !== about.name || email !== about.email : name !== '' && email !== '';

  return (
    <Page title="Git" about="For the folder of the open chat, unless it says otherwise." problem={problem || trouble} loading={!data}>
      {data && (
        <>
          <Group title="This folder">
            {about === null && <p className="text-sm text-gray-500">It has no history yet. The Git tab starts one when you open it.</p>}
            {about && (
              <>
                <Row label="Branch"><span className="text-sm text-gray-300">{about.branch || 'none'}</span></Row>
                <Row label="Servers">
                  <span className="break-all text-right text-sm text-gray-300">
                    {about.remotes.length === 0 ? 'none, so everything stays on this computer' : about.remotes.map((item) => `${item.name}: ${item.url}`).join(', ')}
                  </span>
                </Row>
                <form onSubmit={(e) => { e.preventDefault(); void save(); }}>
                  <Row label="Commits are made as" about="Saved for this folder only">
                    <span className="flex flex-wrap gap-2">
                      <input required value={name} onChange={(e) => setName(e.target.value)} aria-label="Name" placeholder="Name" className={`w-40 ${FIELD}`} />
                      <input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} aria-label="Email" placeholder="Email" className={`w-56 ${FIELD}`} />
                      {changed && <button className={MAIN}>Save</button>}
                    </span>
                  </Row>
                </form>
              </>
            )}
          </Group>
          <Group title="Commit messages">
            <Row label="Suggested messages" about="The small model writes them from what is staged. You can change them before you commit.">
              <select aria-label="Style of commit messages" value={commitStyle} onChange={(e) => setCommitStyle(e.target.value as typeof commitStyle)} className={FIELD}>
                <option value="conventional">feat: add the adder</option>
                <option value="plain">Add the adder</option>
              </select>
            </Row>
          </Group>
          <Group title="What the agent may do" about="In every folder. This stops the git command in the terminal of the agent, not a script that calls git.">
            {(['commit', 'push'] as const).map((what) => (
              <Row key={what} label={MAY[what]}>
                <select aria-label={MAY[what]} value={data.git[what]} onChange={(e) => void change('git', { name: what, allowed: e.target.value })} className={FIELD}>
                  <option value="ask">as other commands in the chat</option>
                  <option value="never">never</option>
                </select>
              </Row>
            ))}
          </Group>
        </>
      )}
    </Page>
  );
}
