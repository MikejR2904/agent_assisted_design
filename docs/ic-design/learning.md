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

## What was taken for granted

A lesson comes from something that failed. An assumption is questioned before that.

- **Two lists.** `specifications/assumptions/assumptions.yaml` has those of the specification (`ASM-...`). Agents
  write down their own while they work, with what would show that they are wrong, the work at risk and the files that
  rest on them. An agent in a chip chat is told which ones of the specification nobody has shown.
- **Who settles it.** A tool result settles one of a chat when it has a bound, or a person does under *Settings*,
  *Learning*. Only a person settles one of the specification, with a name and with what shows it. A locked
  specification has to be reopened first.
- **Before a signature.** The open gate lists what is still taken for granted, and whoever signs has to write what
  happens if it is wrong. It does not keep the gate shut, because
  some can only be tested later. A `CRITICAL` one of the specification that is open or wrong does keep gate 1 shut, as
  before. A wrong one that is less than critical is reported as a gap and shown in red, and the gate can still open.
- **When one is wrong.** A report is marked *Look again* when it was made from a file that the agent named as resting on
  it, until a report is made from a changed file. What the agent did not name is not marked. A wrong one of the
  specification marks no report: change the specification, and the reports made from it are old by themselves.

### Do the same kinds fail in different work?

    python -m tools.assumption_study

`tools/assumption_study/cases.yaml` has 27 failures from four pieces of recorded work: two CPUs, the model of one
tile, and the draft of the specification. 7 were slips, where nothing wrong was believed. Of the 20 wrong assumptions:

- Most often wrong: what a tool does or its output means (5), what is allowed or was specified (4), and that a check is
  like real use (4).
- The same one came back once: in both CPUs the testbench released reset on a clock edge. The agent had no record of it.
- 17 of 20 are of a kind that also failed in another piece of work. Kinds that fall at random give 16, so this shows
  nothing. The spread over the kinds does not differ between the four by more than chance (0.47), but with five
  failures each the test would miss a real difference in more than half of all cases.

So the question is open. About 15 failures from each of four flows would show a large difference in about 90% of cases. To
know how often a kind fails, assumptions that held must be counted too, which the Learning page does from now on.
Claude chose and labelled the cases and wrote some of the failures; nobody else has checked them. Three of the four
pieces of work were done by the same model.

## In the platform

    python -m tools.flow_server

starts the SDK's server with these tools added: `get_flow_state`, `get_flow_memory`, `propose_lesson`,
`report_lesson_outcome` and `decide_lesson`. The backend reads them at `/api/agent-runtime/flow/state` and
`/flow/memory`. The page of Nailong needs none of this: *Settings*, *Learning* shows cases and lessons and lets you
decide on them. The server needs `AGENT_RUNTIME_AUTH_TOKEN` and, for decisions,
`AGENT_RUNTIME_APPROVER_TOKEN`: two different secrets of at least 32 characters, the same in the backend.
