---
name: verify-rtl
description: Tests the Verilog against the specification and the reference model, and shows with planted faults that each test can fail. Use when the reports of gate G2 are good, when a test fails, or before anyone calls a block verified.
allowed-tools: read_file glob grep write_testbench write_rtl run_lint run_elaboration run_simulation run_formal run_fault_check
metadata:
  gate: G3-verification
  status: draft
---
# Verify the Verilog

Goal: evidence that each requirement holds, from checks that have been seen to fail.

1. Take the tests of `specifications/verification/tests.yaml` for this block. Write a table: requirement,
   test, what is compared, planted fault. A requirement without a line is a gap to report.
2. Write each test from the requirement and the model, without copying values from the Verilog. Print
   how many comparisons were made, and fail when it is zero. List the test in `tb/tests.yaml`. It prints
   `compared: N`, `differences: N`, and `result: pass` when it is content.
3. Order: small directed cases, then the extremes, then random programs with random bus delays and
   slots used again. Print the seed.
4. Prove control rules such as hazards, commit and one result for each instruction: see
   [proofs](references/proofs.md), then run `run_formal`. Name the size a proof holds for and each
   assumption.
5. List [the planted faults](references/planted-faults.md) in `tb/faults.yaml` and run `run_fault_check`. If a fault goes
   unnoticed, repair the test first. The earlier pass was worth nothing for that claim.
6. When a test fails, reduce it to the shortest program that still fails. Find the first cycle in which
   design and model differ, then the cause. Then decide which of the three is wrong: design, test or
   model.

Rules
- Do not change the design and its test in the same step.
- Never remove, skip or loosen a test to get a pass. If a test is wrong, show the requirement it breaks.
- "Not run" and "not proven" are results. Report them as such, never as passed.

Done when all tests ran and passed, no assertion is unproven or unreached, and no planted fault went
unnoticed. Report comparisons, seeds, proof depth and what has no check.
