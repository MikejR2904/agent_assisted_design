# Nailong

A chat with a coding agent that works in a folder of this computer, with the gates of the chip flow beside it.
The agent is the one of the `nailong` command, so it has the same tools, skills, memory, lessons and settings.

## Start

    pnpm install
    pnpm --filter shared build
    pnpm dev

Open http://localhost:3000. The backend starts the agent with the first chat. Choose a service, its key and a model
under *Menu*, *Settings*, *Models*. If the `nailong` command is set up already, it is all there.

| Variable | Meaning |
| --- | --- |
| `AGENT_CHAT_PYTHON` | Python that has `nailong_cli`. Without it: the environment of `../nailong-agent-sdk/apps/nailong_cli`. |
| `AGENT_CHAT_URL`, `AGENT_CHAT_TOKEN` | Use an engine that already runs (`python -m tools.flow_agent`) instead of starting one. |
| `HOST` | Address the backend listens on, `localhost` by default. |

Chats and the terminal answer only to this computer, whatever `HOST` says, because both run commands.

## What is where

| Place | What |
| --- | --- |
| Left | *New chat*, *Search chats*, and the tabs *Chats*, *Files* and *Git*. The button beside the name hides it all. |
| Left, at the bottom | *Menu*: settings, the classic agent chat and the condition of the experiment. |
| Top | *Chat*, *Gates*, *Forks* once there is one, *Changes*, *Evidence* and *Editor*, then the buttons for the terminal and the details. |
| Details, closed at first | This chat: time, cost, steps and your decisions. |

The page is light or dark as the computer is. *Menu*, *Settings*, *General* sets one of them for good.

## Where the agent works

- **The chip design**: this repository. The six gates are in force.
- **An empty workspace**: the folder of the chosen condition.
- **Another folder**: any folder you name. Gates are in force when it has a `specifications/` folder.

Files, Git, Editor and Terminal show the folder of the open chat.

## What you can do

| To | Do |
| --- | --- |
| Set what it may do without asking | The menu in the message box: ask first, edit freely, plan only and others. It can change at any time. |
| Let it plan first | Choose *Plan only*, then *Carry out the plan*. |
| Name a file, run a command | `@` and `/` |
| Correct it while it works | Type and press Enter. Ctrl+Enter sends the message when it is done. |
| Stop it | Esc. Messages that were not sent return to the message box. |
| Review | *Changes* shows the difference since the chat began. Click a line to comment, then send the comments. |
| Go back | *Go back* on one of your messages: files, conversation or both. *Put files back again* undoes it. |
| Try something else in a copy | *Fork* under the message box copies the whole chat. The fork beside one of your messages copies what came before it and puts the message in the box to change. The first chat stays as it is. See [Forks](#forks). |
| Find something that was said | *Search chats*, or Ctrl+Shift+F. It looks through the chats of every folder and finds messages that have all the words. |
| See where a number comes from | Click it under *Gates* or *Forks*. |
| Find out why a number failed | *Why?* beside it under *Gates*. See [Why a number failed](#why-a-number-failed). |
| Check that a chat was not changed afterwards | *Evidence* |
| Read the log, or take it along | *Evidence*, then *Read the log* beside a message, or *Download the record* |
| Look at waves | Open a `.vcd` file under *Files*. Click to read the values at a time. |
| Let it work at set times | *Settings*, *Schedules* |
| Be led through the design of the chip | `/chip-flow`, see [the guide](ic-design/workflow.md) |
| See what a gate needs | Click it above the chat, or open *Gates*. |
| Complete a gate or send it back | *Gates*, then *Review and sign* or *Send back*. It takes the passphrase of the role. |

With the gates in force, writing Verilog before the specification is locked fails, and the agent sees why. Only
you can lock the specification or approve a decision.

## Forks

A fork goes on from the same conversation, in one of two ways:

- **With its own files.** It gets a copy of the folder as it is now, so both chats can work at the same time. The
  copy is under `.nailong/copies`. In a git repository it is a worktree with a branch of its own.
- **In the same folder.** Good for a question. The two chats take turns.

*Forks* shows which chat came from which, and what each folder reached: gates, reports, area, timing, power, the
files that differ, cost and time. A number nobody measured says so.

- *Keep this one* shows first what will change, and asks why. The files that differ become those of the fork.
  Nothing is merged, because a mix of two designs would have results that belong to neither. The choice, its reason
  and the numbers of all forks at that moment are kept in `.nailong/copies/choices.jsonl`.
- *Take the last choice back* restores the files, as long as nobody changed them since.
- *Remove its files* frees the space. What differs stays in a zip file, and the chat goes on in the folder itself.

## Where a number comes from

Click a number. The page shows the report and who made it, the files it was made from, the step that wrote each file
with your message and your answer, the requirement or decision behind the limit, and who decided on the gate. A step
is named only when it left exactly the content the tool read. Otherwise the page says that it does not know.

Each step says whether the signed record has the same message, input and files. When it does not, the page shows what
was signed. This says where a result comes from. It does not prove which step caused it.

## Why a number failed

*Why?* compares the last run where the number was good with the first bad one after it.

1. **Where to look first.** The files that changed in between. Those that the report names come first, then those
   whose module or test it names, then the largest changes. This order is a guess.
2. **Find the change that did it.** In a copy, it puts changes back and runs the same tool again until the fewest
   changes are left that make the number good. It asks no model. When the tool is not on this computer, the test
   becomes a job like any other.

It says *Proven* only when the failure repeats, putting the change back makes the number good both times, and no part
of the change can be left out. It also says when two changes fail only together, when the result differs from run to
run, and when the cause is outside the files. A file that was changed in several steps leads to the step where it
went wrong. When the file is part of a test or of the specification, the design may have been wrong before and the
check only became better.

After a proof the page lists what was built on the change: reports, decisions, forks, lessons and chats that read it.
Such a report says *Look again* at its gate until the number is good or the change is gone. Its gate is not shut.
*Draft a lesson from this* fills in what the test showed. You correct it and keep it with your name.

## Evidence

*Evidence* compares the open chat with the signed record of the engine: every message, step and file. It names what
was changed, added or left out, lists who allowed or decided what, and checks the logs of gates, lessons and causes
line by line. It ends with what the check cannot catch.

The tools that check the design note which files they read. When a report is bad, the record therefore leads on to
the files that had to change before the same tool passed, and to the message that wrote each of them. It does not
say whether the old file was wrong or the new one only lets the check pass: that is for you to look at. A report
that came back from another computer has no such note.

*Read the log* opens what was recorded for one message. *Turn by turn* shows each call of the model with its time and
tokens, what it was sent, what each tool was given and gave back, who allowed it, and the files it wrote. *Every
event* lists both chains line by line, with search. Long texts are shortened on the page and whole in the download.

*Download the record* gives one zip file with a readable log, both chains, everything the model was sent and
answered, every tool result, every version of a file it wrote, the logs of the gates, and the result of the check. Its
`README.md` says what is where. Look before you share it: it holds your messages and the contents of files. Reasoning
that a model reports is counted and not included.

The record is in `.nailong/workspace`. The key that signs it, and the copies that are compared, are in
`~/.nailong-agent-sdk`, outside the project. Set `NAILONG_ANCHOR_HOME` to keep them elsewhere, best where you cannot
change them yourself. The files that each tool read are kept in `.nailong/kept`, because a test needs them again.

## Chip tools

The agent can run lint (verilator), elaboration (yosys) and simulation (iverilog) when the gate before them is open.
They read the project and write only their report. A simulation runs code of the project, so it asks you first.

Where one of these is missing, Vivado does its work. The newest one in the usual folders is used, such as
`C:/Xilinx/Vivado`. `NAILONG_VIVADO` names another folder, or `off`. Its lint is what it says while it reads and
elaborates the design (wrong widths, latches, signals nobody drives), which is less than verilator finds. The record of
a report names the tool that made it. Building a simulation starts Webtalk, the usage report of Xilinx.

A folder with `rtl/` or `tb/` and without `specifications/` follows no gates. The agent has the same tools there, as far
as they are installed, and they write to `reports/`.

A tool that is not on this computer becomes a job:

1. Under *Gates*, *Pack the job*, then *Download the job*. The agent does this too when it needs the tool.
2. Unpack it on a computer that has the tool, such as the lab server, and run `python3 run.py`. It needs Python 3.9.
3. *Bring the result back* with the file `result-ID.zip`.

A result counts only for the files it was made from. Change one and the job is out of date. Nothing proves on which
computer a result was made, so whoever brings it answers for it, and the record says so.

Simulation runs the tests listed in `tb/tests.yaml`:

    tests:
      - {id: TEST-001, top: tb_mac_row, files: [tb/tb_mac_row.sv]}
    not_simulated:
      TEST-003: shown by the reference model

`plusargs` and `seconds` are optional. A test prints `compared: N`, `differences: N` and, when it is content,
`result: pass`. One that compared nothing has not passed. What a failed
test printed is shown to the agent, and all that the tools said is in `reports/simulation.log`. Waves of `$dumpfile` go to `reports/waves`.

The agent can also plant faults in a copy of the Verilog, to see whether the tests notice: see
[Planted faults](ic-design/workflow.md#planted-faults).

## A CPU as a task

`tools/cpu_check/cpu.md` asks for a simple RV32I CPU. Copy it into an empty folder with `rtl/` and `tb/`, let the agent
write the CPU and its own tests, and then check it with programs that the agent has not seen:

    python -m tools.cpu_check FOLDER

This compares every finished instruction and every store with a model, over each instruction at its edges and 200 random
programs (`--random`, `--seed`). The harder task is `cpu_pipeline.md`, checked with `--pipeline`: the memories are clocked,
and a limit on the cycles of each program makes a pipeline with forwarding necessary. It answers a question that the agent's own tests cannot: whether a design that passes
them is right.

## Gates

*Gates* shows the way from the specification to signoff. Each gate has its question, its reports with every number
beside its limit, the tools it opens and locks, and who signs. Area, timing and power are at the top, and what
happened at the gates is at the bottom. "Not connected yet" means that the agent of a chat cannot run that tool.

- **Only a person completes a gate.** Good reports make it ready. *Review and sign* asks the questions of the gate, with
  links to the files that answer them, and why this is enough. Each needs an answer of at least 20 characters, and the
  answers are signed and kept with the gate. What you wrote stays while you look at the files. It is gone when you
  reload the page or when a file of the gate changes.
- A report in doubt and what nobody has shown yet become questions too. After a change, the review lists the files that
  changed since the gate was last approved.
- A completed gate locks its files for the agent: the specification and model, the Verilog, the testbenches, the
  constraints. *Open it for changes again* unlocks them, with a reason.
- Simulation may run before the Verilog gate is signed, so that repairs need no signature each time. Verification cannot
  be signed before it.
- The first time a role signs in a project, the page asks for a passphrase and makes its key. The key is kept
  encrypted in `~/.flow-gates`, outside the project. A lost passphrase cannot be recovered.
- A number that misses its limit can be accepted only with a reason. A missing or old report cannot.
- A signature counts for the state you looked at. Change a file and the gate shuts again.
- While the agent works in the folder nobody can decide.
- `python -m tools.flow_gates` does the same in a terminal.
- In a folder without `specifications/` the page shows the gates as a plan, and none of them holds.

## Looking at files

The editor shows Markdown, tables (CSV, TSV), diagrams (`.mmd`, and `mermaid` blocks in Markdown), pictures and PDF
files as they are meant to look. Three buttons above the file choose text, both side by side, or the preview, which
follows what you type before it is saved. A link in a document opens the file it names. A picture from the web is shown
as a link, because fetching it would tell its server what you read. Of the diagrams of Mermaid, only flowcharts are
drawn. Any other is shown as text.

## Map

*Map* draws the design from its specification. Nothing in it is drawn by hand, so it changes with the files.

| View | What | Drawn from |
| --- | --- | --- |
| Blocks | How the parts work together. A click shows what a block has to do, the open decisions behind it, its files and its neighbours | every `.mmd` file in the manifest, `architectural/components.yaml` |
| Chip flow | Which gate opens which tool, and which report which gate needs, with their state now | the gates |
| Order of work | Which stage waits for which, with its tests and decisions | `verification/order-of-work.csv` |
| What rests on what | What one requirement, number or decision needs, and all that has to be looked at again when it changes | `depends_on`, `decided_by`, `assumes`, `tests` and the names of numbers |

`components.yaml` gives each block of the diagram its requirements and the patterns of its files. An entry with
`source: proposed` was not checked by a person yet, and the map says so. The checker of the specification reports a
block that names a requirement that does not exist. *Order of work* shows the plan: nobody records yet which stage is
finished.

## How it looks

Rules for anyone who adds a page. They stand in `tailwind.config.js`, `components/shell/Shell.tsx` and `components/settings/controls.tsx`.

- Lists and tables are rows with a thin line between them. A box is for something to fill in or something that floats.
- Yellow marks where you are and the one main button. It is not a decoration.
- An icon stands alone as a button, or shows a state. It does not stand in front of a title.
- No text is smaller than 13 pixels. Titles of pages use the serif letters, titles inside a page are bold.
- Only what floats over the page has a shadow.

## Settings

*Menu*, *Settings*. What you change counts from the next message of each chat.

| Page | What | Kept in |
| --- | --- | --- |
| General | Colours, the editor, the agents and keys of the classic chat | this browser |
| Models | Services with their keys, and which model does the chats, the small tasks and the replacing | `~/.nailong/config.toml` |
| Agents | Agents the chat can hand work to, each with its own model and rights | see below |
| Extensions | What comes with Nailong, and your own tools, hooks, MCP servers and skills | see *Extensions* |
| Permissions | Most steps, most money, the web, what is always allowed | `~/.nailong/config.toml`, `permissions.toml` |
| Memory | Rules in every request, findings to accept, notes, wiki, instruction files | `.nailong/` of the folder, pinned rules also in your own |
| Learning | Lessons to accept or take back, what was taken for granted and whether it holds, the errors, skills, and files of what was learned that something other than Nailong changed (not used until you accept them) | `.nailong/lessons`, `.nailong/assumptions`, `.gates/lessons.jsonl`; which kinds of assumptions fail, without text, in `~/.nailong/assumptions` |
| Schedules | Work at set times in this folder, each time in a new chat | `~/.nailong/nailong-app-schedules.json` |
| Usage | Money, turns, time and tokens by model and day, and numbers of the chip flow | counted from `.nailong/chats`, `.nailong/small-tasks.jsonl`, `.gates` |
| Git | Name and email for commits, style of suggested messages, whether the agent may commit or push | `.git/config`, this browser, `config.toml` |

- **One key for everything.** The chats, the agents, help in the editor and commit messages ask the services under
  *Models*. The key is in the credential store of the computer. The page can save or remove it and never shows it.
  Only the classic chat has keys of its own.
- **Agents are files.** `~/.nailong/agents/NAME.md` is there in every folder, `.nailong/agents/NAME.md` in one,
  and the page copies them from one to the other. Agents in `.claude/agents` are used too. When a name is there twice,
  the one of the folder counts. To share agents of a folder, let git keep `.nailong/agents`.
- **Prices** are saved when a service that says them is asked for its models, as OpenRouter does. A call without a
  known price is counted as such and never as free.
- **Schedules** run only while Nailong runs. A time that was missed is made up for once. Nobody is there to answer, so
  whatever needs you is declined. A run ends at its limit of money or after 30 minutes. A model without a known price
  is held only by the time. The gates count as in every chat.
- **The most money for a chat** counts what the service says it charged, and the price list where it says nothing. A
  turn that reaches it stops after that model call, which is still paid for.
- **Suggesting code while you type** is off until you switch it on, because it asks a model at every pause.
- A folder can have settings of its own in `.nailong/config.toml`. They come first, and *Models* says so. They cannot
  send your key to another address unless you trust the folder with `nailong --trust-project`.

## Extensions

*Settings*, *Extensions* shows what comes with Nailong and what you added. The gates and the signed record have no
switch. The files are the ones the `nailong` command uses, so both agree.

| What | How it is added | Kept in |
| --- | --- | --- |
| Tool | Write the Python function, or let the agent write it with `propose_tool` | `.nailong/tools`, `~/.nailong/tools` |
| Hook | Choose the moment, the tools, the command, and whether a failure stops the action | `[[hooks]]` in `config.toml` |
| MCP server | Give the command or the address, start it once, tick the tools it may offer | `~/.nailong/mcp.json` |
| Skill | Write when to use it and its steps | `.nailong/skills` |

- **A tool waits for you.** The page reads the file without running it. *Try it once* runs it in a copy of the folder,
  in a process of its own and without your keys. Switching on holds for exactly the text you read. When the file
  changes, it is off again. The agent cannot switch on a tool it wrote.
- **A tool says where it writes**, with `WRITES = ["docs"]` in its file. A server has the same field on the page.
  `PROJECT` in the file is the folder of the project.
- **The gates hold for them.** In a chip project, `rtl/`, `tb/`, `constraints/` and `model/` must be named and open.
  `specifications/`, `reports/`, `netlist/`, `layout/` and `.gates/` belong to the flow. After each call, a change that
  was not allowed is put back and the call fails. Files over 32 MB are noticed and cannot be put back.
- **Each version is on record.** `.nailong/extensions/log.jsonl` says what was switched on or off and what each chat
  started with. It is signed, *Evidence* checks it, and the download holds it. The code of each version of a tool is in
  `.nailong/extensions/held`. Values of variables and headers of a server are left out, as they can be keys.
- A server that does not start is left out of the chat, and the chat says so.

## Limits

- The key that signs is on this computer. Somebody who can work as you can sign a changed record again.
- The signed record is not in git. In a fresh clone, the lines of `.gates` count as older than the signatures.
- *Why?* needs a good run to compare with, and files that were kept. Runs from before 30 December 2026 have none.
  It tries 60 runs at most, so a slow simulation can take long.
- A proof shows which change made the number fail, not what in it was wrong or why the agent wrote it.

- Chats in one folder take turns. Chats in different folders, and forks with their own files, run at the same time.
- There is no sandbox on Windows. A command you allow can do what you can do, and it could write a file that a
  gate protects. The gates notice changed reports, not every changed file.
- No real chip tool has run through Nailong yet, only stand-ins. The patterns that read the reports may need fitting.
- Synthesis, layout and power have no tool in the chat yet. Those numbers stay "not measured".
- The limits for area, timing and power belong to an invented product until the decisions on Tensor-V are made.
- A fork with its own files takes as much space as the folder without its git history. What was said before the fork
  is counted once under *Usage*, and only the first chat can put its files back.
- Going back restores files the agent edited with its tools, not what a command changed.
- A hook is your own command and is not held by the gates. Neither is what an added tool or a server writes after its
  call has ended, or outside the project.
- *Never* for commit and push stops the git command of the agent, not a script that calls git.
- Tokens are counted only for models with a known price.

## Parts

| Part | Where |
| --- | --- |
| Engine: one agent for each chat, events, approvals | `tools/flow_agent` |
| Gates and chip tools for the agent | `tools/flow_agent/chip.py`, `tools/flow_gates` |
| Gates on the page | `tools/flow_agent/board.py`, `components/agent/GatesPanel.tsx` |
| Forks with their own files, and choosing between them | `tools/flow_agent/copies.py`, `forks.py`, `components/agent/ForksPanel.tsx` |
| Where a number comes from | `tools/flow_agent/trace.py`, `components/agent/TraceDrawer.tsx` |
| The signed record, and comparing with it | `tools/flow_gates/signed.py`, `tools/flow_agent/record.py`, `evidence.py`, `components/agent/EvidencePanel.tsx` |
| Reading and downloading the record | `tools/flow_agent/log.py`, `components/agent/LogDrawer.tsx` |
| Why a number failed | `tools/flow_agent/why.py`, `tools/flow_tools/swap.py`, `components/agent/WhyItFailed.tsx` |
| What was built on a wrong change | `tools/flow_agent/contain.py`, `tools/flow_lessons/causes.py` |
| Lint, elaboration, simulation and jobs | `tools/flow_tools` |
| The RV32I task and its checker | `tools/cpu_check` |
| Extensions: the page, trying, the gates around them, the record of versions | `tools/flow_agent/extensions.py`, `try_out.py`, `fence.py`, `versions.py`, `components/settings/ExtensionSettings.tsx` |
| Map | `tools/flow_agent/design_map.py`, `components/map`, `lib/diagram` |
| Preview of files | `components/preview`, `lib/preview` |
| Search and schedules | `tools/flow_agent/search.py`, `schedules.py`, `components/ChatSearch.tsx` |
| Waves | `packages/frontend/src/lib/wave`, `components/wave` |
| Settings | `tools/flow_agent/settings.py`, `agents.py`, `learned.py`, `usage.py`, `components/settings` |
| One question to the small model | `tools/flow_agent/small_task.py`, `packages/backend/src/agent-chat/smallTask.ts` |
| Backend: starts the engine and passes requests on | `packages/backend/src/agent-chat`, `routes/agentChat.routes.ts` |
| Page | `packages/frontend/src/app/page.tsx`, `components/agent`, `components/shell`, `hooks/useAgentChat.ts` |
| Colours, light and dark | `packages/frontend/src/app/globals.css` |
| Logo | `packages/frontend/public/nailong.svg`, `nailong-head.svg`, `src/app/icon.svg` |

Each chat keeps its events in `.nailong/chats/` of its folder.
