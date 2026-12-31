# The specification

This folder says what is to be built and how it will be judged. People and agents work from it. If code
and specification differ, one of them is wrong: do not bring them together silently.

Draft 0.1.0 of Tensor-V. It is **not locked**: decisions in `assumptions/decisions.yaml` are open.

## Where things are

| Path | Holds |
| --- | --- |
| `design.yaml` | Name, version, and which categories an agent is shown at each stage |
| `values.yaml` | Every number, once, with its source, and the rules that must hold between them |
| `coverage.yaml` | The questions a specification has to answer, and where this one does |
| `architectural/components.yaml` | What each block of the block diagram is for: its requirements and its files. The *Map* of Nailong shows it |
| `functional/` `architectural/` `interface/` `ppa/` `pdk/` `verification/` `safety-security/` | One folder for each category of the framework document. `requirements.yaml` holds what must be true, the other files explain |
| `assumptions/` | Open decisions, assumptions, and what in the proposal cannot stand |
| `specification-manifest.yaml` | The list of files the SDK reads |
| `generated/` | Made by the checker. Do not edit. Read `generated/specification.md` for everything in one text |

## How to change it

1. Change the source file, never `generated/`. Put a number in `values.yaml` and name it in the text as `{array.side}`.
2. Ask what rests on it: `python -m tools.spec_gate impact array.side`
3. Run `python -m tools.spec_gate build` and settle the gaps it lists.
4. Settle a decision by setting `status: approved` and `approved_by: your name`. Agents must not do this.
5. When you are satisfied, lock it with `/lock` in `python -m tools.spec_studio --as "your name"`. That signs
   gate 1, so the Verilog can be started, and writes down the version. Then commit and tag it.
   (`python -m tools.spec_gate lock` only writes down the version. It opens no gate.)

You can do steps 1 to 5 in conversation with an agent: see `tools/spec_studio/README.md`.

After a lock, raise `version` in `design.yaml` before the next change: the first number when
architecture, function or interfaces change, the second for new requirements, the third for corrections.

The checker needs Python with the nailong-agent-sdk installed. On this computer run it from the root of
the repository with `C:\dev\nailong-agent-sdk\.venv\Scripts\python.exe -m tools.spec_gate check`.

## For agents

- `python -m tools.spec_gate context rtl-development` gives what belongs to one stage. The stages are in `design.yaml`.
- `python -m tools.spec_gate catalog rtl-development` gives the same as a requirement catalog of the SDK. Open
  decisions are in it as questions that must be asked.
- Name the requirement you work on. If something is missing, say so; do not fill it in.

## What the checker finds, and what it does not

It finds missing answers, files no agent is shown, vague words, numbers written by hand, rules that do not
hold, names that lead nowhere, circles, requirements without a test, and decisions nobody approved. It does
not understand the text. Two sentences that contradict each other in words, or a requirement nobody thought
of, need a person or a model to read them.
