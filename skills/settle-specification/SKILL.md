---
name: settle-specification
description: Finds what is still open in the chip specification and settles it with the person, one decision at a time. Use while gate G1 is shut, when a requirement is unclear, or when a later stage finds that the specification is wrong.
allowed-tools: read_file glob grep write_specification change_specification check_specification write_model run_model
metadata:
  gate: G1-specification
  status: draft
---
# Settle the specification

Goal: no critical gap, and a model that behaves as the requirements say. The person decides and locks.

1. Run `check_specification`. Read `specifications/assumptions/decisions.yaml`. Start with the decision
   that most requirements rest on, not with the easiest one.
2. For each open point give two or three choices, what each costs, and the one you would take. Ask at
   most two questions at a time.
3. Look for what a gap check cannot see:
   - Something is counted or stored, but no instruction or register reads it out.
   - More accesses in one cycle than the memory has ports.
   - A field with no range, no reset value, or no answer for a value outside the range.
   - A proof planned for a smaller size than the design, without a reason why that is enough.
   - Two requirements that cannot both hold. Name both ids.
   - A limit without a unit, a corner, a workload or a source.
4. When words are not enough, write a small model and work out the expected output by hand first. Try
   the smallest and largest value, zero, a tie, and one step past each limit.
5. After a change run `check_specification`, and `run_model` if the model was touched.

Rules
- A choice the person has not made is an open decision with a default. A hint is not a decision.
- A number stands once, in `values.yaml`, with its source. Text names it, such as {array.side}.
- Do not weaken a requirement because it is hard to meet. Say what it costs and ask.

Done when `check_specification` shows no critical gap and `run_model` shows no failed behaviour. Then
list what is still open and ask the person to look at the gate.
