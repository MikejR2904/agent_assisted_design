# How the flow learns

    python -m tools.flow_lessons                             see cases and lessons
    python -m tools.flow_lessons accept L-001 --as NAME      decide on one

1. **Case.** The gate log keeps every run of a check. A case starts when a check fails and ends when the same check
   passes. It keeps what was missed, how many runs it took, and which files changed between the last failure and the
   pass. Nobody writes a case, so nobody can improve it.
2. **Proposal.** An agent (`lesson_propose`, or `chip_lesson_propose` in the chat) names the cause, the signs, what to do and the limits. At least two
   repaired cases of one gate must support it. One proven cause is enough: *Why?* beside a failed number in Nailong
   finds it by putting changes back, and drafts the lesson for a person to correct and keep.
3. **Decision.** A person accepts or rejects it. Before that, no agent is given the lesson.
4. **Use.** An accepted lesson is given to agents that work towards its gate, and each time is counted.
5. **Test.** `lesson_outcome` (`chip_lesson_outcome` in the chat) reports whether it held in a later case. A case it was drawn from does not count, nor
   does "it held" for a check that is still failing. One failure marks the lesson as disputed, and it is no longer
   given until a person decides again.

Lessons are in `.gates/lessons.jsonl` and proven causes in `.gates/causes.jsonl`. Both are chained by hash, and each
line is also in the signed record of the engine, so a changed or removed line is noticed.

## Limits

- The files that changed are a fact. Which change was the repair, and why the check failed, is the agent's claim,
  unless the lesson names a proven cause (`C-...`).
- Whether an agent followed a lesson it was given is only known when it reports an outcome.
- A lesson decision names a person but is not signed with a key, as a gate decision is.

## In the platform

    python -m tools.flow_server

starts the SDK's server with these tools added: `get_flow_state`, `get_flow_memory`, `propose_lesson`,
`report_lesson_outcome` and `decide_lesson`. The backend reads them at `/api/agent-runtime/flow/state` and
`/flow/memory`. The page of Nailong needs none of this: *Settings*, *Learning* shows cases and lessons and lets you
decide on them. The server needs `AGENT_RUNTIME_AUTH_TOKEN` and, for decisions,
`AGENT_RUNTIME_APPROVER_TOKEN`: two different secrets of at least 32 characters, the same in the backend.
