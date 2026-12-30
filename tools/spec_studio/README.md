# Specification studio

Talk with an agent until the specification is right, try it out as a small C++ or Python model, and lock it.
This is the work before gate 1.

    python -m tools.flow_gates key architect          once; you choose a passphrase
    python -m tools.spec_studio --as "your name"      needs OPENROUTER_API_KEY

| The agent may | Only you may |
| --- | --- |
| discuss alternatives and what they cost | approve a decision: `/settle DEC-003` |
| write and change files in `specifications/` | confirm an assumption: `/settle ASM-002 what confirms it` |
| write programs in `model/` | allow the programs to run on your computer |
| check for gaps and run the model | `/lock` and `/reopen reason` |

An agent cannot approve a decision, remove one or make it less severe. After `/lock` it cannot write in
`specifications/` or `model/` until you reopen them, and reopening shuts every later gate.

## The model

`model/behaviours.yaml` lists what the design should do: the requirement, a program, its arguments, the output
you expect, and how that output was worked out without running the program. Read that last part. An expectation
copied from the program proves nothing.

Gate 1 needs at least one behaviour, none that differs, and for every functional requirement either a behaviour
or a reason under `not_shown`. Gate 3 later compares the Verilog with this model.

## Limits

- The programs run as you, without a sandbox. They do not get the key of the model provider, and they end after
  30 seconds. Look at them before you say yes.
- C++ needs `g++`.
- The agent can write a poor requirement that passes every check. `/lock` shows the open gaps, the questions
  that are said not to apply and the results of the model, so that you can judge.
