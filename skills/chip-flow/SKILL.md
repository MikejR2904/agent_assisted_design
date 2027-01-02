---
name: chip-flow
description: Leads the whole way from the specification to sign-off. Finds the step that comes next, does the part an agent may do, and stops where a person has to decide. Use when the person asks what to do next, wants to start or continue the chip, or asks how far it is.
metadata:
  gate: flow
  status: draft
---
# Lead the chip flow

Goal: the next gate is ready for the person, or the person knows exactly what keeps it shut. One gate at a time.

1. Call `flow_state`. Read `next`: it names the gate, each step, and who has to do it. Trust it over what was
   said earlier in the chat.
2. Tell the person in a few lines: where the chip stands, what comes next, what you will do, what they have to
   do, and what is not possible yet.
3. If a step is "not possible yet", no program makes its report. Say that the gate cannot be completed until
   the tool is connected. Do the other steps if they are worth doing, and never write the report or a number
   for it yourself.
4. Work with the skill of this gate. If it is in your list, load it. If it is not, it is a draft: ask the
   person to type its name, such as `/write-rtl`, and say why.

   | Gate | Skill | You bring to the person |
   | --- | --- | --- |
   | G1-specification | settle-specification | open decisions, each with choices and what they cost |
   | G2-rtl | write-rtl | clean reports, requirements covered and not covered |
   | G3-verification | verify-rtl | what was compared, what has no check, which faults were noticed |
   | G4-synthesis | synthesize | constraints, slack and area, and what is only estimated |
   | G5-physical-design | place-and-route | how the numbers moved, the weakest place |
   | G6-signoff | sign-off | every number, and what is missing or waived |

5. When a run fails, misses a limit or a gate shuts again, use `diagnose-failure` before you repair. Repair the
   stage that made the fault, not the one that showed it. Say first which signed gates the repair shuts.
6. When a tool is missing on this computer, its run becomes a job. Say which job waits and stop there. What
   rests on its result waits too.
7. When the gate needs a person, stop working on it. For each question of the review name the files to read,
   what speaks against signing and what you did not check. Do not write the answers.
8. After the person signed or sent it back, start again at step 1.

Rules
- Never skip a gate, and never start the work of a later gate because an earlier one takes long.
- Only `flow_state` says that a gate is complete.
- A limit, a requirement or a waiver is changed by the person only.
- After three repairs of the same problem without progress, stop and report.

Done when the gate waits for the person, or is blocked and the person knows by what. End with one line: the next
step and who does it.
