# Working on the chip with skills and gates

Start with [the guide](workflow.md): what to do at each step, and what runs today.

| Part | Answers | Where |
| --- | --- | --- |
| Specification | What do we build, and with which numbers? | `specifications/` |
| Gates | May this step start? | `tools/flow_gates` |
| Skills | How is this step done well? | `skills/` |
| Chip tools | Does it hold? Lint, elaboration, simulation and planted faults | `tools/flow_tools`, [how to use them](../nailong.md#chip-tools) |
| Lessons | What did failed checks teach us? | `tools/flow_lessons`, [how it works](learning.md) |
| Metrics | How did it go? | `tools/flow_metrics`, [list](metrics.md) |

A skill gives advice, and a gate enforces. What must hold therefore stands in a gate, and a skill may be wrong
without letting a bad design through.

## The skills

| Gate | Skill | Beside it |
| --- | --- | --- |
| all | `chip-flow`, which leads through the steps | |
| G1 specification | `settle-specification` | |
| G2 Verilog | `write-rtl` | pitfalls of the tile unit |
| G3 verification | `verify-rtl` | planted faults and the test that must notice each |
| G4 synthesis | `synthesize` | checklist for constraints |
| G5 physical design | `place-and-route` | steps and symptoms |
| G6 sign-off | `sign-off` | |
| any | `diagnose-failure` | classes of failure and who repairs them |

All are drafts until a person has read them. To approve one, change `status` to `approved` in its header.

    python -m tools.flow_skills check
    python -m tools.flow_skills show G2-rtl

In an agent of the SDK:

    Agent(..., skills=skills_for(read_skills(root / "skills"), "G2-rtl"),
          before_tool=[gates.before_tool], after_tool=[gates.after_tool])

The studio for the specification takes its skill with `python -m tools.spec_studio --as NAME --skill`.

## Write or change a skill

1. Start from a failure you have seen, not from a textbook. The model knows the textbook.
2. Write a task for it first, in `tools/flow_skills/tasks.yaml`, with one right answer. See how often the model
   gets it right without the skill. If it always does, you need no skill.
3. Write the skill: at most 80 lines, goal, steps, rules, and when it is done. Details go into `references/`.
4. Name requirements by id and numbers by name, such as {array.side}. Never copy a number.
5. Run `check`. It finds ids, values, tools and links that do not exist, and tools that open too late.
6. Compare with and without the skill. Look at the tasks that got worse, not only at the average.
7. A person approves it. An agent may propose a change, and never approves one.

A lesson from a run goes the same way: failure, task, change, comparison, approval.

## Limits

- DeepSeek V4.1 Flash answered all 12 questions right in three trials each, with and without the skill. The questions
  are too easy to show whether a skill helps. The test needs open work, such as writing a block that hidden tests grade.
- Only the tools up to simulation are connected. [The guide](workflow.md#what-runs-today) lists each.
- Several tasks ask for something their skill says. They show whether the advice gets through, not whether designs
  get better. For that, use blocks nobody used while writing the skills, and grade them with a simulator.
- The advice on synthesis, layout and sign-off comes from documentation and general practice.
- The web platform reads `skills/<agent id>_SKILL.md` and not these folders. It does not use them yet.
