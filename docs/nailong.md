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
| Left | *New chat*, and the tabs *Chats*, *Files* and *Git*. The button beside the name hides it all. |
| Left, at the bottom | *Menu*: settings, the classic agent chat and the condition of the experiment. |
| Top | *Chat*, *Gates*, *Changes* and *Editor*, then the buttons for the terminal and the details. |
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
| Try something else in a copy | *Fork* under the message box copies the whole chat. The fork beside one of your messages copies what came before it and puts the message in the box to change. The first chat stays as it is. |
| See what a gate needs | Click it above the chat, or open *Gates*. |
| Approve a gate or send it back | *Gates*, then *Approve* or *Send back*. It takes the passphrase of the role. |

With the gates in force, writing Verilog before the specification is locked fails, and the agent sees why. Only
you can lock the specification or approve a decision.

## Gates

*Gates* shows the way from the specification to signoff. Each gate has its question, its reports with every number
beside its limit, the tools it opens and locks, and who signs. Area, timing and power are at the top, and what
happened at the gates is at the bottom. "Not connected yet" means that the agent of a chat cannot run that tool.

- The first time a role signs in a project, the page asks for a passphrase and makes its key. The key is kept
  encrypted in `~/.flow-gates`, outside the project. A lost passphrase cannot be recovered.
- A number that misses its limit can be approved only with a reason. A missing or old report cannot.
- A signature counts for the state you looked at. Change a file and the gate shuts again.
- While the agent works in the folder nobody can decide.
- `python -m tools.flow_gates` does the same in a terminal.
- In a folder without `specifications/` the page shows the gates as a plan, and none of them holds.

## Settings

*Menu*, *Settings*. What you change counts from the next message of each chat.

| Page | What | Kept in |
| --- | --- | --- |
| General | Colours, the editor, the agents and keys of the classic chat | this browser |
| Models | Services with their keys, and which model does the chats, the small tasks and the replacing | `~/.config/nailong/config.toml` |
| Agents | Agents the chat can hand work to, each with its own model and rights | see below |
| Permissions | Most steps, most money, the web, what is always allowed | `~/.config/nailong/config.toml`, `permissions.toml` |
| Memory | Rules in every request, findings to accept, notes, wiki, instruction files | `.nailong/` of the folder, pinned rules also in your own |
| Learning | Lessons to accept or take back, the errors behind them, skills | `.nailong/lessons`, `.gates/lessons.jsonl` |
| Usage | Money, turns, time and tokens by model and day, and numbers of the chip flow | counted from `.nailong/chats`, `.nailong/small-tasks.jsonl`, `.gates` |
| Git | Name and email for commits, style of suggested messages, whether the agent may commit or push | `.git/config`, this browser, `config.toml` |

- **One key for everything.** The chats, the agents, help in the editor and commit messages ask the services under
  *Models*. The key is in the credential store of the computer. The page can save or remove it and never shows it.
  Only the classic chat has keys of its own.
- **Agents are files.** `~/.config/nailong/agents/NAME.md` is there in every folder, `.nailong/agents/NAME.md` in one,
  and the page copies them from one to the other. Agents in `.claude/agents` are used too. When a name is there twice,
  the one of the folder counts. To share agents of a folder, let git keep `.nailong/agents`.
- **Prices** are saved when a service that says them is asked for its models, as OpenRouter does. A call without a
  known price is counted as such and never as free.
- **Suggesting code while you type** is off until you switch it on, because it asks a model at every pause.
- A folder can have settings of its own in `.nailong/config.toml`. They come first, and *Models* says so. They cannot
  send your key to another address unless you trust the folder with `nailong --trust-project`.

## Limits

- Chats in one folder take turns. Chats in different folders run at the same time.
- There is no sandbox on Windows. A command you allow can do what you can do, and it could write a file that a
  gate protects. The gates notice changed reports, not every changed file.
- A fork copies the conversation and not the files: both chats work in the same folder. What was said before the fork
  is counted once under *Usage*, and only the first chat can put its files back.
- Going back restores files the agent edited with its tools, not what a command changed.
- *Never* for commit and push stops the git command of the agent, not a script that calls git.
- Tokens are counted only for models with a known price.

## Parts

| Part | Where |
| --- | --- |
| Engine: one agent for each chat, events, approvals | `tools/flow_agent` |
| Gates and chip tools for the agent | `tools/flow_agent/chip.py`, `tools/flow_gates` |
| Gates on the page | `tools/flow_agent/board.py`, `components/agent/GatesPanel.tsx` |
| Settings | `tools/flow_agent/settings.py`, `agents.py`, `learned.py`, `usage.py`, `components/settings` |
| One question to the small model | `tools/flow_agent/small_task.py`, `packages/backend/src/agent-chat/smallTask.ts` |
| Backend: starts the engine and passes requests on | `packages/backend/src/agent-chat`, `routes/agentChat.routes.ts` |
| Page | `packages/frontend/src/app/page.tsx`, `components/agent`, `components/shell`, `hooks/useAgentChat.ts` |
| Colours, light and dark | `packages/frontend/src/app/globals.css` |
| Logo | `packages/frontend/public/nailong.svg`, `nailong-head.svg`, `src/app/icon.svg` |

Each chat keeps its events in `.nailong/chats/` of its folder.
