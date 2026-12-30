# Design gates

A gate opens the tools of the next step.

| Gate | Needs | Signed by | Opens |
|---|---|---|---|
| G1 specification locked | no critical gap; the high-level model behaves as expected | architect | writing Verilog and testbenches, lint |
| G2 Verilog coding | no lint error, latch or missing module | nobody, opens by itself | simulation, proofs |
| G3 verification | tests, random programs against the model, proofs, planted faults | verification lead | synthesis |
| G4 synthesis | complete constraints, timing and area estimate, netlist equal to the Verilog | physical lead | place and route, timing |
| G5 physical design | everything routed, no routing violation, area | physical lead | power, layout checks |
| G6 sign-off | timing in the corners, power, layout rules, layout against netlist | physical lead or architect | integration |

G2 takes no signature, because every repair found in verification changes the Verilog and would need a new one.
The signature of G3 covers the Verilog. To sign G2 as well, name a role under `signed_by` in `flow.yaml`.

A gate is open only while all of this holds:

1. The gate before it is open.
2. Each report was written by its tool, finished, and was not touched since.
3. The files the report was made from are still the same.
4. Each number keeps its limit. A number that is not in the report is a problem, never a zero.
5. A person who may sign this gate has signed exactly this state with their own key.

Nothing stores "approved". The state is worked out from the files each time, so a changed file shuts its gate
and every later one. While G1 is open the specification and the model are locked; see `tools/spec_studio`.

`flow.yaml` holds the gates, limits and signers. A limit can name a value of the specification, such as
`verification.programs`. A flow in which a gate waits for a tool that it shuts is refused when it is read.

    python -m tools.flow_gates status
    python -m tools.flow_gates key ROLE
    python -m tools.flow_gates approve GATE --as ROLE [--waive "NUMBER=REASON"]
    python -m tools.flow_gates send-back GATE --as ROLE --why REASON

A limit that is missed can be waived with a reason. A missing or old report cannot.

**In an agent of the SDK**, which itself knows nothing of gates:

    gates = Gates(read_flow(path), root, root / ".gates/log.jsonl", known(root))
    Agent(..., before_tool=[gates.before_tool], after_tool=[gates.after_tool], recoverable_refusals=True)

**Signed lines.** `open_gates(root, sign=signing(root))` writes each line of the log also into the signed record of the
SDK, in `.nailong/workspace`. The command line and Nailong do this. The content of the files a report was made from is
kept in `.nailong/kept`, by its digest.

## Limits

- The web platform has its own G1 to G4 in `GateService.ts` and does not use these gates yet.
- Only G1 works on real files today. `tools/flow_tools` writes the reports on lint, elaboration and simulation, tested
  with stand-ins. The tools after that have made-up reports, and their number patterns in `flow.yaml` have to be
  fitted to the real tools. The power and area limits belong to an invented
  product.
- Only tools that go through the agent are held back. A general shell tool would go around the gates, so do not
  list one in the flow.
- Private keys lie encrypted in `.flow-gates` of your home folder. Whoever can change `.gates/people.yaml` can
  name another key, so commit that file and look at its changes.
- A gate checks what it is told to check. It cannot see that a test is weak.
