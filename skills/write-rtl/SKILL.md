---
name: write-rtl
description: Writes and repairs the Verilog of the tile unit from locked requirements, one block at a time, until lint and elaboration are clean. Use when gate G1 is open and a block has to be written, or when verification has found a fault in it.
allowed-tools: read_file glob grep write_rtl write_testbench run_lint run_elaboration
metadata:
  gate: G2-rtl
  status: draft
---
# Write the Verilog

Goal: a block that does what its requirements say, with no lint error, latch or missing module.

1. Take one block. List the ids of its requirements and read them with
   `specifications/values.yaml` and `specifications/interface/instructions.csv`.
2. Before any code write down: ports, clock and reset, what is registered, latency in cycles, what
   happens on a stall, and what happens on an error. If the specification does not say, stop and ask.
   The specification is locked, so propose the change and do not work around it.
3. Read [the pitfalls of this unit](references/tile-unit-pitfalls.md) for the block you write.
4. Write the block. Sizes are parameters named after `values.yaml`, not numbers in the code.
5. Run `run_lint`, then `run_elaboration`. Repair the first error first; later ones often follow from it.
   Change one thing at a time. If a tool is not installed here, it packs a job for a computer that has
   it: say so and stop, because nothing has been checked yet.
6. Read your code once more for each of these, one at a time: width and sign, reset, a stall on the last
   beat, the first and last item, two events in the same cycle.

Rules
- Never silence a warning to get a clean report. Repair it, or say why it is harmless.
- Clean lint says nothing about behaviour. Do not write that the block works.
- Do not write the expected results of a test from your own Verilog. They come from the model.
- After three repairs of the same error without progress, stop and report what you tried.

Done when both reports are clean. Report the requirement ids covered, those not covered, and each
assumption you made.
