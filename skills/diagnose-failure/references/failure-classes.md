# Classes of failure

| Class | Signs | Goes to |
| --- | --- | --- |
| Machine | command not found, no licence, no permission, disk full, time limit | the person; leave the design alone |
| Setup | library or file not found, wrong top module, missing file in the list | scripts and file list |
| Syntax | parse error, unknown module, ports do not match | `write-rtl` |
| Behaviour | differs from the model, assertion fails | `verify-rtl` to reduce it, then `write-rtl` |
| Weak check | passes with no comparison, assertion never reached, planted fault unnoticed | `verify-rtl` |
| Constraint | path without a constraint, no clock, exception too wide | `synthesize` |
| Quality | negative slack, too large, too much power, crowded routing | the stage that made it; see below |
| Specification | two requirements conflict, a case is not described | `settle-specification`, and the person |

For a missed quality limit look at the earliest stage first:

1. Is the limit itself real, with a source? If not: the person.
2. Is the path real, with a right constraint? If not: `synthesize`.
3. Is it bad after synthesis already? Then the structure of the Verilog is the cause: `write-rtl`.
4. Is it good after synthesis and bad after placement? Then wires are the cause: `place-and-route`.

A gate that was open and is shut again names the changed file. Undo the change if nobody wanted it. If it was
wanted, run the named tools again. Do not edit a report.
