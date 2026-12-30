---
name: sign-off
description: Collects the final evidence for timing, power, layout rules and layout against netlist, and tells the person what is measured, missing or waived. Use when gate G5 is open and the block is to be handed over.
allowed-tools: read_file glob grep run_opensta run_power run_drc run_lvs
metadata:
  gate: G6-signoff
  status: draft
---
# Sign off

Goal: a person can decide from your report without opening a log.

1. List every number that G6 asks for, with its limit and source, from `tools/flow_gates/flow.yaml`.
2. Run the tools on the final layout. All of them must read the same layout, netlist and constraints.
3. For timing name the corner, the mode, and whether the wires were extracted. Setup is judged at the
   slow corner and hold at the fast one. A corner that was not run is missing.
4. For power name the workload the activity comes from. Power without real activity is a guess.
5. For each layout violation name rule, place and cause.
6. Write a table: number, value, limit, source, report. Write "not measured" where there is no value.

Rules
- A waiver belongs to the person. Give the reason for and against it, and what could go wrong.
- Never carry a number over from an earlier stage. An estimate is not a result.
- A changed input makes the old reports worthless, even when the change looks harmless.
- Say first what is bad or missing. Then what is good.

Done when every number has a value or stands as not measured, and the person has the list of what they
would accept by signing.
