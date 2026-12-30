---
name: place-and-route
description: Takes the netlist through floorplan, placement, clock tree and routing, and finds the cause when a step fails or a number gets worse. Use when gate G4 is open and the layout is built or repaired.
allowed-tools: read_file glob grep write_constraints run_openroad run_opensta
metadata:
  gate: G5-physical-design
  status: draft
---
# Place and route

Goal: a layout with every net routed, no routing violation, and an area inside its limit.

1. Read the limits and the constraints that G4 was signed with. Keep each experiment in its own variant
   and write down tool version, settings and seed.
2. Go step by step and look at each result before the next: see [steps and symptoms](references/steps.md).
   Do not start the whole flow and read only the end.
3. After each step note slack, total negative slack, area and overflow. A number that gets much worse at a
   step points to that step.
4. When a step fails, find where, then why. Change one setting. Repair the floorplan before you add
   iterations to the router.
5. Compare two settings with at least three seeds each. A difference smaller than the spread between
   seeds is not an improvement.

Rules
- If the netlist fails timing already, place and route will not save it. Go back to `synthesize`.
- Do not skip a repair step or shrink a memory and then report the numbers as those of the design.
- Do not change the clock, the limits or the constraints to make a step pass.
- "The flow finished" is no result. Quote the numbers of the report.

Done when no net is unrouted, no routing violation is left and the area is inside its limit. Report how the
numbers moved from step to step, and the weakest point of the layout.
