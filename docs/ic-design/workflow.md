# From specification to sign-off: the guide

Type `/chip-flow` in a chat in the chip design. It says where the chip stands, does the part an agent may do, and
stops where you have to decide. *Gates* shows the same next step, and so does `python -m tools.flow_gates next`.

**Today the flow carries a design through specification, Verilog, simulation, planted faults and proofs. Gate 3 can be completed once SymbiYosys
has run on a computer that has it. The same holds for gate 4 with yosys, OpenSTA and
EQY. No design can complete gate 5 or 6 yet**, because these ask for reports that no program here writes.

## Who does what

| | Does | Never does |
| --- | --- | --- |
| You | decide, review, sign, give exceptions | |
| The agent | writes, runs the tools, repairs, shows you what speaks against signing | signs, answers the review, changes a limit |
| The gate | counts a report only when its tool wrote it from the files as they are now | trusts a text or an old number |

## What runs today

| Gate | Tool | Answers | Runs |
| --- | --- | --- | --- |
| G1 specification | `check_specification` | Is something missing or undecided? | yes |
| G1 specification | `run_model` | Does a small model behave as required? | yes |
| G2 Verilog | `run_lint` | Is the code clean? | yes, verilator or Vivado |
| G2 Verilog | `run_elaboration` | Do the modules fit together, without latches? | yes, yosys or Vivado |
| G3 verification | `run_simulation` | Do the tests pass? | yes, iverilog or Vivado |
| G3 verification | `run_formal` | Are the control rules proven? | yes, SymbiYosys, mostly on another computer |
| G3 verification | `run_fault_check` | Would the tests notice a fault? | yes, iverilog or Vivado |
| G4 synthesis | `run_synthesis` | Area and estimated timing | yes, yosys and OpenSTA, mostly on another computer |
| G4 synthesis | `run_equivalence` | Is the netlist the same design? | yes, EQY, mostly on another computer |
| G5 physical design | `run_openroad` | Floorplan, placement, clock, routing | no |
| G6 sign-off | `run_opensta` | Timing with real wires, in each corner | no |
| G6 sign-off | `run_power` | Power at a real workload | no |
| G6 sign-off | `run_drc` | Does the layout keep the rules of the factory? | no |
| G6 sign-off | `run_lvs` | Is the layout the netlist? | no |

No gate asks for these, although a chip needs them: crossings between clocks, code coverage, simulation of the
netlist, scan chains for the test after production, voltage drop in the power grid, and pads. Memories have no step
of their own either.

## Step by step

Start each step with `/chip-flow`. Every skill is a draft, so the agent cannot load one by itself: you type its name.
It can once you set `status: approved` in the header of its `SKILL.md`.

### 1. Specification

1. `/settle-specification`. The agent shows what is open, with choices. Settle the decisions in the
   [studio](../../tools/spec_studio/README.md): `python -m tools.spec_studio --as "your name"`, then `/settle DEC-001`.
2. Let it write a small model in `model/`, with expected results that were worked out without the program.
3. Ready when there is no critical gap and no behaviour differs.
4. *Gates*, *Review and sign*, as `architect`. The specification and the model are now locked.

### 2. Verilog

1. `/write-rtl`, with the name of one block. Take the blocks in the order of
   `specifications/verification/order-of-work.csv`.
2. Ready when lint and elaboration are clean. Clean code is not correct code.
3. Simulation may start now. Sign as `rtl-lead` when the Verilog no longer changes, because signing locks it.

### 3. Verification

1. `/verify-rtl`. Tests go into `tb/` and are listed in `tb/tests.yaml`.
2. A failed test leads back to step 2, or to step 1 when the specification is wrong.
3. Plant faults: list them in `tb/faults.yaml`, and `run_fault_check` shows whether the tests notice. See
   [Planted faults](#planted-faults).
4. **Stops here today**: proofs have no tool.

#### Planted faults

A test that passes says little until it was seen to fail. Each entry of `tb/faults.yaml` is one mistake a designer
could make:

    faults:
      - id: FAULT-001
        what: one factor is treated as unsigned
        file: array/pe.sv                  below rtl/
        find: $signed(a) * $signed(b)      stands in the file exactly once
        put: a * $signed(b)
        tests: [TEST-002]                  those that should notice

The tool plants one at a time in a copy and runs the tests it names. Your files stay as they are. The gate needs at
least one fault, none that nobody noticed, and no simulated test that never noticed one.

- The tests must pass without a fault, before and after. Otherwise there is no report.
- A fault that cannot be planted, changes only comments or does not compile counts as not noticed.
- `harmless: why` is for a change that leaves the behaviour the same. It is planted all the same, and the report
  names it. Judge the reason yourself when you sign.
- A fault is noticed when the test fails in any way, also when it does not end. Whether it failed for the right
  reason is in `reports/faults.log`.
- The agent chooses these faults, so it can choose easy ones. Ask for one you thought of yourself.

**Automatic faults.** The same run therefore plants up to 20 faults that the program makes from `rtl/` by fixed rules,
such as `+` for `-`, `<=` for `<` or a condition turned around. Which ones follows from the Verilog alone, and the kinds
take turns. The same Verilog always gives the same faults. They show how much the tests let through.

- For each one let through, the report shows the line before and after. Usually a test is missing.
- Some change nothing that anyone could ever see. Then say why in `tb/faults.yaml`:

      automatic:
        AUTO-1a2b3c: the value is never read in this state

  It stays in the report, and you judge the reason when you sign.
- *automatic faults noticed* is a fairer measure of the tests than the faults someone chose. It is no proof: 20 faults
  are a sample, and a real mistake can be of a kind the rules do not know, such as a forgotten case.

#### Proofs

A test tries some cases. A proof covers every case, for the rule it states and no other. `formal/proofs.yaml` lists them:

    proofs:
      - id: PROOF-001
        what: an instruction gives one result
        top: commit_checks                 the module with the assertions, mostly a wrapper around a block
        files: [commit_checks.sv]          below formal/
        depth: 20                          cycles the induction looks back, 20 when left out

An assertion has the form `if (busy) assert (!done);` in a clocked `always` block. The free yosys does not read `|->`.
The tool asks two questions about each proof:

- Does every assertion hold in a run of any length? "No wrong run of up to 20 cycles was found" is not yet a proof. It
  needs more depth, or another assertion that says what always holds in between.
- Is each condition ever true? `if (busy) assert (...)` is proven as well when `busy` never happens, and says nothing.

The gate needs at least one assertion, all proven and all reached. What to look at when you sign:

- **Every `assume` in the report.** The proof holds only where these hold. A wrong one can hide a real fault.
- Whether the assertions say what the requirement says. No tool knows that.
- The size. A proof for four slots says nothing about sixteen.

For a wrong run, the waves are in `reports/waves/PROOF-001.vcd`.

### 4. Synthesis

`/synthesize` holds the advice. `constraints/` needs two kinds of files:

    constraints/synthesis.yaml
      top: tile
      libraries:                           below PDK_ROOT of the computer that runs it
        - sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__ss_100C_1v60.lib

and the timing constraints, `constraints/*.sdc`. To OpenSTA such a file is a program, so the flow accepts only plain
constraints: one on a line, no `if`, `foreach` or `source`.

`run_synthesis` writes the netlist and its report. Look at these first, because the slack means nothing without them:

- **Paths without a constraint**, each port or register by name. Zero is the limit.
- **Every exception**, such as a false path. Each one takes paths out of the check. The review asks what makes it true.
- **Registers**. Far fewer than you expect means that logic was removed.

The slack is an estimate without wires, in the one corner of the library you named. The real one comes after the layout.
The area is that of the cells alone. When a cell has no area in the library, the report gives no area at all.

`run_equivalence` then proves that the netlist does what the Verilog does, part by part. It accepts only the netlist of
the last synthesis report. A part it could not decide counts as different, and the report says which of the two it was.
Synthesis keeps the codes of the states as they are in the Verilog, so that the two can be compared. That can cost some
area.

### 5 and 6. Layout and sign-off

`/place-and-route` and `/sign-off` hold the advice for these steps. The gates and their limits are
there, and no tool is connected. The limits are those of an invented product, so decide your own first.

## When something goes wrong

| You see | Do |
| --- | --- |
| A run failed, or a number misses its limit | `/diagnose-failure`, or *Why?* beside the number |
| "not installed", and a job waits | *Gates*, download the job, run it on the other computer, bring the result back |
| A gate that was complete is shut | a file changed after it was signed; the review lists which |
| A completed gate has to change | *Open it for changes again*, with a reason; every later gate shuts too |
| "not possible yet" | the tool is not connected; nothing you or the agent write can replace its report |

The classic agent chat under *Menu* does not follow this guide. It has four gates of its own and can start OpenROAD and
OpenSTA where they are installed, without these gates and their reports. Use the normal chat for the chip.

## Tensor-V today

The repository holds the specification and no `model/`, `rtl/` or `tb/` yet. `check_specification` finds six critical
gaps:

- Four decisions are yours: DEC-001, DEC-002, DEC-005 and DEC-008.
- The port list is missing. It comes from the chosen release of CVA6.
- ASM-002, about the data cache, is to be settled by a trial with Verilog, which gate 1 does not open yet. Make the
  trial in a separate folder with `rtl/` and `tb/` and no `specifications/`, where no gate holds. Then settle it with
  what the trial showed.

## What to connect next

Layout, timing with wires, power and the two checks of the layout, with OpenROAD, OpenSTA, KLayout or Magic, and Netgen.

All of them, the proofs, synthesis and its comparison need tools that are not on this computer. They would go to the lab server as jobs, as the proofs do. Proofs, synthesis and comparison were
built from the source of their tools and tried with stand-ins only, so the first real runs may show something to
repair.
