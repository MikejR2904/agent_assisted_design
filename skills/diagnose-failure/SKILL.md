---
name: diagnose-failure
description: Finds the first cause of a failed tool run or a refused gate and sends it to the right stage. Use whenever a tool fails, a report misses a limit, a gate shuts again, or the same repair has failed twice.
allowed-tools: read_file glob grep
metadata:
  gate: any
  status: draft
---
# Diagnose a failure

Goal: one cause, with the line that shows it, and the stage that has to repair it.

1. Read the log from the top and find the first error. Later ones are often its consequences. Count
   repeated messages, do not read each.
2. Ask whether the tool did its work at all: did it finish, are its outputs new, did it read all files?
3. Put it in one class with [the table](references/failure-classes.md). Trouble with the machine or
   the setup is no design fault, so leave the design alone.
4. Name two possible causes and the cheapest check that tells them apart. Do that check first.
5. Follow the cause back. A failure in timing can come from the constraints, one in simulation from the
   specification. The stage that shows a fault is often not the stage that made it.
6. Change one thing and run the same command. If the number did not move as you said it would, your cause
   was wrong. Take the change back.

Rules
- Do not repair what you cannot explain.
- Do not move a limit, a test or a constraint to make a failure go away.
- After three attempts at one cause, stop. Report what you tried, what each showed, and what you would ask
  a person.

Report: symptom, first error with file and line, class, cause, how you checked it, stage to repair, and
which gates shut because of it.
