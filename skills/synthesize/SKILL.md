---
name: synthesize
description: Writes timing constraints, runs synthesis and compares the netlist with the Verilog, and says what the estimates do and do not show. Use when gate G3 is open, or when timing or area after synthesis misses its limit.
allowed-tools: read_file glob grep write_constraints write_rtl run_synthesis run_equivalence
metadata:
  gate: G4-synthesis
  status: draft
---
# Synthesize

Goal: a netlist equal to the Verilog, with every path constrained, inside its limits.

1. Read REQ-PDK-003 and DEC-009. As long as nobody has approved the process, do not start this stage for
   Tensor-V. Tell the person what is missing.
2. Read the libraries, corners and limits from the specification and `tools/flow_gates/flow.yaml`. Never
   take a number from memory.
3. Write `constraints/synthesis.yaml` with `top` and `libraries`, and the constraints with
   [the checklist](references/constraints.md): one on a line, without `if`, `foreach` or `source`. Then
   run `run_synthesis`.
4. Before you read slack, check that the result means something: number of paths without a constraint,
   registers near the expected count, no memory built from registers, no module missing.
5. Run `run_equivalence`. Explain each point that differs, and each that could not be decided.
6. If a limit is missed, group the failing paths by cause and offer up to three remedies, cheapest
   first. The worst path is in `reports/synthesis.log`.
   A change of the Verilog shuts G2 and G3 again. Say so.

Rules
- Never lengthen the clock period, add an exception or drop a corner to remove a violation. These change
  the requirement, and only the person may do that.
- An exception needs the line of Verilog or the rule of the interface that makes it true.
- Slack here is an estimate without real wires. Never call it timing closure.
- A value that is not in the report is unknown. Never write 0 for it.

Done when no path is unconstrained, the limits hold and no point differs. Report the clock, corner, area,
slack and what is only estimated.
