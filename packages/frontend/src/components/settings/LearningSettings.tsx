'use client';

import { useSettings } from '@/hooks/useSettings';
import type { Learning, Lesson } from '@/lib/agentChat/settings';
import { Assumptions } from './Assumptions';
import { CARD, Decide, Group, Page, PLAIN } from './controls';

const WAITS = new Set(['proposed', 'disputed']);

/** Lessons from errors. An agent proposes one, a person decides, and later work tests it. */
export function LearningSettings({ workspace }: { workspace: string }) {
  const { data, problem, change } = useSettings('learning', workspace);
  const waiting = data?.lessons.filter((item) => WAITS.has(item.status)) ?? [];
  const decided = data?.lessons.filter((item) => !WAITS.has(item.status)) ?? [];
  const decide = (item: Lesson) => (accept: boolean, why: string, by: string) =>
    change('lesson', { id: item.id, from: item.from, digest: item.digest, accept, why, by });
  return (
    <Page title="Learning" about="Nailong keeps its errors and proposes lessons from them. No agent gets a lesson before you accept it." problem={problem} loading={!data}>
      {data && (
        <>
          {data.changed.length > 0 && (
            <Group title="Changed outside Nailong" about="Nothing in these files is used until you have looked at them.">
              {data.changed.map((item) => (
                <div key={item.file} className={`space-y-2 ${CARD}`}>
                  <p className="text-gray-100">{item.file}</p>
                  <p className="break-words text-warning">{item.why}</p>
                  <button onClick={() => change('accept-changed', { file: item.file })} className={PLAIN}>It is right as it is now</button>
                </div>
              ))}
            </Group>
          )}
          <Group title="Lessons that wait for you">
            {waiting.length === 0 && <p className="text-sm text-gray-500">None. A lesson needs errors that were repaired.</p>}
            {waiting.map((item) => (
              <LessonCard key={`${item.from}-${item.id}`} lesson={item}>
                <Decide needsName={item.from === 'chip'} onDecide={decide(item)} />
              </LessonCard>
            ))}
          </Group>
          {decided.length > 0 && (
            <Group title="Lessons you decided on">
              {decided.map((item) => (
                <LessonCard key={`${item.from}-${item.id}`} lesson={item}>
                  {item.status === 'accepted' && <Decide accepted needsName={item.from === 'chip'} onDecide={decide(item)} />}
                </LessonCard>
              ))}
            </Group>
          )}
          <Assumptions assumptions={data.assumptions} kinds={data.kinds} change={change} />
          <Errors errors={data.errors} />
          {(data.decisions.length > 0 || data.unread) && (
            <Group title="Decisions of the specification">
              {data.unread && <p className="break-words text-sm text-warning">They cannot be read: {data.unread}</p>}
              {data.decisions.map((item) => (
                <p key={item.id} className="text-sm text-gray-300">{item.id}: {item.question} <span className={item.status === 'approved' ? 'text-success' : 'text-gray-500'}>{item.status}</span></p>
              ))}
            </Group>
          )}
          <Group title="Skills for the chip flow" about="Guides the agent reads before a step. A draft was not approved by anybody yet.">
            {data.skills.map((skill) => (
              <p key={skill.name} className="text-sm text-gray-300">{skill.name} <span className="text-gray-500">{skill.status}. {skill.description}</span></p>
            ))}
          </Group>
        </>
      )}
    </Page>
  );
}

function LessonCard({ lesson, children }: { lesson: Lesson; children: React.ReactNode }) {
  const tested = lesson.held + lesson.failed;
  return (
    <div className={`space-y-2 ${CARD}`}>
      <div className="flex flex-wrap items-baseline gap-x-3">
        <span className="text-gray-100">{lesson.id}</span>
        <span className="text-gray-500">{lesson.from === 'chip' ? `chip flow, gate ${lesson.about}` : 'from chats'}</span>
        <span className={`ml-auto ${lesson.status === 'accepted' ? 'text-success' : lesson.status === 'disputed' ? 'text-error' : 'text-gray-500'}`}>{lesson.status}</span>
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        {([['Do', lesson.do], ['Signs', lesson.signs], ['Cause', lesson.cause], ['Limits', lesson.limits]] as const).filter(([, text]) => text).map(([name, text]) => (
          <div key={name} className="contents"><dt className="text-gray-500">{name}</dt><dd className="text-gray-300">{text}</dd></div>
        ))}
      </dl>
      <p className="text-gray-500">
        Used {lesson.used} time{lesson.used === 1 ? '' : 's'}. {tested > 0 ? `Held ${lesson.held} of ${tested} times.` : 'Not tested in later work yet.'}
        {lesson.why && ` ${lesson.why}`}
      </p>
      <details><summary className="cursor-pointer text-gray-500">Where it comes from ({lesson.cases.length})</summary>
        <ul className="mt-1 space-y-1 text-gray-400">{lesson.cases.map((item) => <li key={item}>{item}</li>)}</ul>
      </details>
      {children}
    </div>
  );
}

function Errors({ errors }: { errors: Learning['errors'] }) {
  return (
    <Group title="Errors it can learn from">
      {errors.length === 0 && <p className="text-sm text-gray-500">None kept yet. They come from checks that failed and from work you called wrong.</p>}
      {errors.map((item) => (
        <p key={item.id} className="text-sm text-gray-300">
          {item.id}: {item.text} <span className={item.repaired ? 'text-success' : 'text-warning'}>{item.repaired ? 'repaired' : 'open'}</span>
          {(item.cause || item.note) && <span className="block text-gray-500">{[item.cause && `Cause: ${item.cause}`, item.note].filter(Boolean).join('. ')}</span>}
        </p>
      ))}
    </Group>
  );
}
