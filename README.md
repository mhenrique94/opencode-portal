# Portal — remote bridge between OpenCode instances

[![tests](https://github.com/mhenrique94/opencode-portal/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/mhenrique94/opencode-portal/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue)

**English** | [Português (pt-BR)](README.pt-BR.md)

Take over a session open in another OpenCode instance — for example, the desktop — and
continue the conversation in this chat as if it were here.

## Table of Contents

- [What it is](#what-it-is)
- [Quick start](#quick-start)
- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Installation](#installation)
- [Usage](#usage)
- [Doctor](#doctor)
- [Security](#security)
- [Limitations](#limitations)
- [Troubleshooting](#troubleshooting)
- [Development](#development)
- [Contributing](#contributing)
- [Smoke](#smoke)
- [Status](#status)
- [License](#license)

## What it is

Portal is a **global** OpenCode tool, independent of the project open in the local chat.
It connects this chat to a remote OpenCode instance to:

- pair a host via link;
- list and choose existing sessions;
- create a session in a host folder, with path validation;
- send messages and commands to the remote session;
- follow the turn and receive only the final agent text, verbatim;
- answer questions, forms, and permissions without leaving the chat.

The **host** does the work — LLM, tools, file reading and writing. The local client only
sends the message and shows the result.

## Quick start

1. Clone the repository and create the three symlinks — see
   [Installation](#installation).
2. Append the [global AGENTS.md block](#global-agentsmd-block) to
   `~/.config/opencode/AGENTS.md`.
3. On the host, generate a pairing link (`opencode pair` or `opencode pair --remote`) and
   pair by passing the link over `stdin`:
   ```bash
   oc-portal pair <alias> < link.txt
   ```
4. Choose the instance and session:
   ```bash
   oc-portal list --json
   oc-portal sessions <alias> --json
   oc-portal use <alias> <sessionID>
   # or create a session in a host folder:
   oc-portal use <alias> --new-dir <caminho-absoluto-do-host>
   ```
5. In the chat, say “connect to `<alias>`”, send messages normally, or run
   `/portal <command> <args>`.

## How it works

```
┌──────────────────────────────┐         ┌──────────────────────────────┐
│ Local client (this chat)     │         │ Remote host (OpenCode)       │
│                              │  HTTPS  │                              │
│ portal skill + /portal       │ + Basic │  /api/info, /api/session     │
│        │                     │ ──────► │  /api/project, /api/fs/list  │
│        ▼                     │         │  /api/command, /prompt,      │
│  oc-portal (Python)          │         │  /wait, forms                │
│   ├─ local registry/state    │         │  /api/permission             │
│   ├─ per-chat queue          │ ◄────── │                              │
│   └─ prompt/wait/extraction  │  final  │  runs LLM and tools          │
└──────────────────────────────┘  text   └──────────────────────────────┘
```

Flow:

1. The local client stores the instance registry and the active state of each chat,
   isolated by `OPENCODE_SESSION_ID`; two chats can keep different sessions.
2. Pairing exchanges the link for a token, written to a file with `0600` permissions and a
   `0700` directory.
3. Each chat chooses an instance and a session; active state is isolated per chat.
4. On send, the script uses the host API (`/prompt` + `/wait`/poll + `/message`) and waits
   for the turn to finish. If a send is already in progress in the chat, the new message
   enters a local FIFO queue and waits its turn.
5. The assistant's final text returns verbatim; reasoning and tool calls stay on the host.
6. Pending forms and permissions can be answered in the chat itself or on the host.

## Requirements

- **Client:** Linux with Python 3.10+ (standard library only; no `jq`, `curl`, `flock`,
  `sha256sum`, or `uuidgen`).
- **Preflight:** `oc-portal --version` and the commands validate Python 3.10+ and `fcntl`;
  if missing, returns `missing_dependency` (exit 2).
- **Host:** OpenCode with the HTTP API enabled, on Linux or Windows. Version 2.5.x is the
  project reference.
- **Network:** HTTPS access to the host. On loopback or a private/LAN network, `http://`
  is also accepted, with a warning.
- **Authentication:** Basic auth with user `opencode` and the pairing token as password.
- **Installation:** the clone can live in any directory; global configuration uses
  symlinks, never copies.

## Installation

The repository is the source of truth. Clone it into any directory — the examples use
`~/opencode-portal`; use whichever directory you prefer:

```bash
git clone https://github.com/mhenrique94/opencode-portal ~/opencode-portal
```

If an old copy already exists at the destinations below, remove it before creating the
links. Then create the three symlinks:

```bash
mkdir -p ~/.local/bin ~/.config/opencode/skills ~/.config/opencode/commands
ln -s ~/opencode-portal/skills/portal ~/.config/opencode/skills/portal
ln -s ~/opencode-portal/commands/portal.md ~/.config/opencode/commands/portal.md
ln -s ~/opencode-portal/bin/oc-portal ~/.local/bin/oc-portal
```

Confirm that the links point to the repository, that `~/.local/bin` is in `PATH`, and that
the script responds:

```bash
readlink -f ~/.config/opencode/skills/portal
readlink -f ~/.config/opencode/commands/portal.md
readlink -f ~/.local/bin/oc-portal
oc-portal --version
```

### Prepare the host

The host is the OpenCode instance that does the work (LLM, tools, and files). It needs:

- **OpenCode 2.5.x** on Linux or Windows, with the HTTP server enabled — the same server
  used by the Web UI and the HTTP API. See the OpenCode Web/server documentation at
  <https://opencode.ai/docs/cli/web/>.
- **Access from the client:** a private network/LAN/VPN (for example, Tailscale) or a
  public tunnel via [OpenTunnel](https://github.com/anomalyco/opentunnel). The tunnel is
  public: protect the host with a password and rotate the token when needed; turn off the
  tunnel when not in use.

The host **does not need** `oc-portal`, this skill, or this command: command and skill
parity is manual and diagnosed by `doctor` (see [Doctor](#doctor)).

Generate the pairing link on the host with `opencode pair` (local access) or
`opencode pair --remote` (remote access via OpenTunnel). The link is a single-use
credential; pass it as text over `stdin` — QR code images are not decoded.

### Global AGENTS.md block

The agent only treats the remote bridge as active when the block below is at the end of
`~/.config/opencode/AGENTS.md` (a local file outside the repository). Append it to the
file:

```markdown
## Portal (remote bridge)
- If `oc-portal` exists, run `oc-portal status --json` at the start of each message.
  Exit 0 with `.active == true`: forward the message with `oc-portal send --json`, text
  via file/stdin, and reply only with `.text`, with no local comments. If a send is
  already in flight, `send` enters the queue and prints `na fila…`.
- Exit 1 (no connection): normal local behavior. Exit 2 or `ok:false`: show the error
  and do **not** execute the message locally.
- If `send` fails: show `error.message` and do not execute locally. On `question`/
  `permission_required`, show the details and follow the `portal` skill (`answer`/`permit`
  after an explicit decision; `source:"precheck"` → normal send; `source:"turn"` →
  `send --retry`). Never answer/decide on your own.
- Remote commands use `/portal <name> <args>`; "disconnect" ends with `oc-portal off`
  (works even with `send` in flight and clears the queue).
```

Confirm that the block is present:

```bash
grep -n 'Portal (remote bridge)' ~/.config/opencode/AGENTS.md
```

### Pairing and token rotation

Generate a new pairing link on the host (`opencode pair` or `opencode pair --remote` for
remote access). The link is a single-use credential: generate it on the spot and do not
reuse it. Pass the link or QR text over `stdin`; images/PNG are not decoded:

```bash
oc-portal pair desktop < link.txt
```

- The alias uses only lowercase letters, digits, and hyphens.
- If the QR has multiple URLs, they are ordered (public `https` → private/LAN `http` →
  loopback), deduplicated, and tried in that order until one redeems the code. A link that
  only points to loopback is rejected; generate it with `opencode pair --remote`.
- A public host requires `https://`; `http://` is accepted only on loopback or a
  private/LAN network, with a warning on `stderr`.
- Text output and `--json` show the alias, the chosen URL, the hostname, and the version —
  never the token. Confirm the chosen URL/hostname with the user before using the
  credential.
- The token is stored at `~/.local/share/opencode/remote/<alias>.token`, mode `0600`, and
  is written by the script without appearing in the output.

To **rotate the URL/token** or import an existing token, use `pair --url` and pass the
token over `stdin` (never in `--url`, an argument, or a visible shell variable):

```bash
oc-portal pair desktop --url https://host.exemplo < token-antigo.token
```

The script validates `/api/info` **before** overwriting. If the alias already exists and
validation fails (401 or network), the old URL and token are preserved; a new alias is not
written on failure. A plain token is accepted only together with `--url`.

Migration **does not delete** the old token file. After confirming that `/api/info`
responds 200 on the alias, remove the old file manually and check that the new one is
`0600`.

## Usage

With the `portal` skill installed, the chat flow is:

1. Ask to connect: “connect to desktop”. The agent lists the instances (`oc-portal list
   --json`) and the host's root sessions (`sessions`), and you choose where to work.
2. For a new session, the agent shows up to 5 recent projects (`projects`) and the “other
   folder” option; navigation uses `browse` (directories only, with `..` and the current
   path) or a typed absolute path. `use <alias> --new-dir <caminho-absoluto-do-host>`
   validates the folder via `fs/list` and creates the session. Use absolute host paths:
   `~` is not expanded, and folders with spaces, another drive, and Windows UNC paths are
   accepted.
3. Once connected, regular messages are sent to the remote session (`oc-portal send
   --json`, text via `stdin`) and the agent shows only the final text, verbatim. The only
   local feedback is `processando…` (and `na fila…` when a send is in flight).
4. `/portal <command> <args>` runs a command in the remote session. If the command does
   not exist on the host (`command_not_found`), the task is resent as a natural-language
   prompt via `send`. Slash commands typed **without** `/portal` are still resolved by the
   local client.
5. Pending questions and permissions are shown with details; you decide in the chat (and
   the agent uses `answer`/`permit`) or on the host itself. Forms, `required` permissions,
   and denied requests require an explicit decision; in the default mode (`--auto`),
   non-`required` permissions may be auto-approved as `once`; with `--ask`, nothing is
   auto-approved.
6. Say “disconnect” to end, clear the chat queue, and return to local behavior.

### Auto-approval and `--ask`

`use` writes `auto` to the active state. The default (`--auto`/`auto:true`) auto-approves
`once` only for **non**-`required` permissions; `required` and denied requests are never
auto-approved. With `--ask` (`auto:false`), every permission is reported and nothing is
auto-approved. The user decides in the chat via `permit` or on the host.

### Queue and concurrency

- The queue is local and FIFO **per chat**: one `send`/`command` at a time; the second one
  is `queued`, prints `na fila…`, and waits its turn. Each send gets its own `idle` and its
  own final text, in order.
- `use` and `off` clear the chat queue (`queued` items and the in-flight record); an
  in-progress send detects the change on the next poll and exits with
  `state_changed`/`not_connected`, without rewriting state/queue. The remote session
  continues.
- `send --retry` reuses the `messageID`, baseline, and timing of the in-flight/failed item
  matching the same text and session (`textHash`), avoiding duplicate prompts. `--retry`
  with no matching item returns `invalid_usage`.
- `use --new-dir --retry` reuses the `id` of the session being created after a timeout,
  avoiding duplicate sessions.
- `command` **has no idempotency**: the endpoint does not accept `id`; on timeout, warn that
  the command may have been executed and **do not retry automatically**. After a question
  or permission with `source:"turn"`, do not repeat the command; if you need the final
  text, continue with `send`. If the pending item came from the precheck
  (`source:"precheck"`), the command has not been sent yet and can run after the answer.

### Forms, questions, and permissions

- `question` returns the form with `{form, source}`. The skill renders the form in a guided
  way: title/description, options with labels, single or multiple selection, `required`,
  `options`/`custom`, `when`/`hidden`, and default. After an explicit decision, assemble
  `Form.Answer` and send the JSON over `stdin`:
  `oc-portal answer <formID> --session <sessionID> < resposta.json`.
- `permission_required` returns `{permission, source}` with action and resources. After an
  explicit decision: `oc-portal permit <requestID> --decision once|always|reject [--message M]`.
- `source` is `precheck` when the prompt has **not** been sent yet: answer and send
  normally (no `--retry`). It is `turn` when the prompt has already been admitted: answer
  and use `send --retry`, which uses the original baseline and does not duplicate the
  prompt.
- `external` (for example, a form that requires a decision on the host) cannot be answered
  in the chat: the skill shows the URL and instructs you to resolve it on the host.
- `answer`/`permit` only accept IDs from the active session or active children; they never
  answer without explicit input. Already-settled IDs return `settled:true`.

### Remote commands

- `/portal <name> <args>` (or `oc-portal command <name> <args> --json`) runs in the host's
  active session and enters the same chat FIFO queue.
- The command must exist on the host; `command_not_found` guides you to resend the task as
  a natural-language prompt via `send`.
- On timeout, the bridge warns that the command may have been executed and does not retry
  automatically. On a question/permission during the command, follow the `source` rule:
  `precheck` may be re-run after the answer; `turn` is not repeated.
- `/portal` with no active connection returns a clear error with instructions to connect.

### Long-running and background tasks

- `send`/`command` wait for completion via `/wait` (long-poll) and polling, checking jobs,
  inbox, and active sessions; subagents are awaited before the final text.
- There is no internal timeout that kills the remote session. The agent can run `send` in
  the harness background and report `.text` when it completes; warn the user before
  starting the remote task.
- Shell/image/video/codemode jobs that keep running when the session becomes idle are
  reported in the `background` field (with `kind`, `id`, and title when available), without
  holding `send` forever.
- An assistant with `finish:"length"` or `"content-filter"` returns the text with a warning
  on `stderr`; `finish:"error"` becomes `remote_error`; `no_response` occurs after a new
  `succeeded` idle with no text, or after `failed`/`interrupted` with no error detail — the
  bridge never invents a response or returns intermediate narration.

### Disconnect and status

- “disconnect” → `oc-portal off`: removes the active state and the chat queue; it is
  idempotent and works even with a `send` in progress (the send stops on the next poll; the
  remote session continues).
- `oc-portal status --json` reads local state **without network**: exit `0` when active
  (with `alias`, `sessionID`, `title`, `directory`, and queue count), `1` when inactive
  (including without `OPENCODE_SESSION_ID`), and `2` when the state is invalid.

### Command summary

| Command | Purpose |
|---------|---------|
| `oc-portal list [--json]` | Lists registered instances and online/offline/auth status. |
| `oc-portal pair <alias> [--url <url>] [--json]` | Pairs via link on stdin or imports/rotates a token with `--url` + token on stdin. |
| `oc-portal sessions <alias> [--limit N] [--json]` | Lists the host's root sessions (default 20; 1..100). |
| `oc-portal projects <alias> [--json]` | Lists the host's recent projects (excludes `global`). |
| `oc-portal browse <alias> [path] [--json]` | Navigates host folders (directories only). |
| `oc-portal use <alias> <sessionID> [--ask\|--auto] [--json]` | Activates an existing session in the chat. |
| `oc-portal use <alias> --new-dir <path> [--title T] [--retry] [--ask\|--auto] [--json]` | Creates and activates a session in an absolute host folder. |
| `oc-portal send [--retry] [--json]` | Sends the message from stdin to the active session. |
| `oc-portal command <name> [args] [--json]` | Runs a remote command in the active session. |
| `oc-portal answer <formID> [--session <id>] [--json]` | Answers a form with JSON from stdin. |
| `oc-portal permit <requestID> --decision once\|always\|reject [--message M] [--session <id>] [--json]` | Answers a permission locally. |
| `oc-portal status [--json]` | Shows the chat's active state without network. |
| `oc-portal off [--json]` | Removes the active state and the chat queue. |
| `oc-portal doctor <alias> [--dir <path>] [--json]` | Compares local and host commands/skills by name. |

Global flags: `--json` (a single JSON document on stdout), `--help`, and `--` (ends flags;
the rest becomes a literal argument). `--version` is a direct invocation
(`oc-portal --version`), not a subcommand flag.

Exit codes: `0` success; `1` `status` with no active connection; `2` invalid usage, missing
dependency, or local precondition (`not_connected`, `state_changed`, `unknown_alias`,
`invalid_url`, `invalid_state`, `invalid_answer`, `--retry` with no item, empty message);
`3` `offline`/`unauthorized`; `4` `remote_error`, `internal_error`, `busy`, `question`,
`permission_required`, `prompt_conflict`, `session_not_found`, `command_not_found`, or
`no_response`; `5` network/wait `timeout`.

## Doctor

`oc-portal doctor <alias> [--dir <path>] [--json]` compares local global commands and
skills with the host's **by name**:

- local commands: `~/.config/opencode/commands/*.md` (name = file without `.md`);
- local skills: `~/.config/opencode/skills/*/SKILL.md` (name = frontmatter `name`);
- file/directory symlinks are followed; the name `portal` is excluded from local and host
  lists;
- queries `GET /api/command` and `GET /api/skill` in the active directory, in `--dir` (an
  absolute host path), or without `location` (global) when there is no active state for
  that alias and no `--dir`;
- reports `local`, `host`, `missingOnHost`, `onlyOnHost`, and `hostVersion` (version from
  `/api/info`; `null` if the host does not report `version`).

The comparison is **by name only**: scripts, dependencies, and arguments of commands and
skills are not checked. The command exits 0 when the host responded, even with gaps; the
text states that the comparison is by name and that scripts/dependencies are not checked.
Command/skill parity on the host is manual: the host does not need `oc-portal`; copy only
the target commands/skills to the remote instance. Run `doctor` when a command fails on
the host or the user asks what is missing.

## Security

- The token is a credential: it lives only at
  `~/.local/share/opencode/remote/<alias>.token`, with mode `0600` and directory `0700`;
  it is never printed, logged, passed in `argv`, or included in JSON.
- The pairing link is a single-use credential: generate it on the spot and do not reuse it.
- Links and tokens enter via `stdin`; the token is stored in a `0600` file.
- If the token is readable by other users, the script tries to fix it to `0600`; if it
  cannot, it refuses to use it.
- The repository is the source of truth: `~/.config/opencode` and `~/.local/bin` receive
  only symlinks, with no copies that could diverge.
- QR code images are not decoded: pairing is done via the link in text.
- The OpenTunnel tunnel is public: prefer a private network (for example, Tailscale),
  rotate the token when needed, and turn off the tunnel when not in use.

## Limitations

- Linux client only (local macOS and Windows are out of scope); the host may be Linux or
  Windows.
- There is no remote file reading or editing from the local client: all work happens on
  the host.
- Reasoning, tool calls, and intermediate events are not mirrored; the local client
  receives only the final text, except for pending questions/permissions and the
  `background` field for long-running tasks.
- Commands and skills are local to each instance: the host needs its own, and parity is
  manual and **by name** (`doctor` diagnoses; scripts/dependencies are not checked).
- Slash commands typed without `/portal` are still resolved by the local client (for
  example, `/implement`).
- The host must be reachable (LAN or tunnel) and previously paired; there is no automatic
  network discovery.
- Creating a session with a new folder (`POST /api/session`) **persists the project** on
  the host. `browse` (`fs/list`) does not persist, but it also does not validate that the
  folder will still exist: if it disappears before the first request, the host responds
  404 and you need to choose another one. `~` is not expanded by the host; provide an
  absolute path.
- The `/api/experimental/session/{id}/wait` and `/api/experimental/job` endpoints are
  experimental on the host: if `/wait` does not exist, the bridge falls back to polling
  `GET /api/session/{id}`; changes to these endpoints may require an update. The bridge
  does not use `opencode run`, `GET /api/location`, or `experimental.machines`.
- `command` has no idempotent `id` in the host contract; on timeout it may have been
  executed and is not retried automatically. `send` uses an idempotent `messageID` and
  accepts `--retry`.
- The busy session check (`busy`) is best-effort and not atomic: the API has no atomic
  refusal and the host may accept a concurrent `steer`.
- Forms and `required` permissions are never answered automatically; denied requests are
  never auto-approved. With `auto:true` (default), only non-`required` permissions may be
  auto-approved as `once`; with `--ask`, nothing is auto-approved. `external` can only be
  resolved on the host.

## Troubleshooting

### `unauthorized` (HTTP 401, exit 3)

Token missing, invalid, or revoked. The active state and queue are preserved and the token
is not deleted silently. Generate a new link and pair again (`oc-portal pair <alias>`) or
rotate with `oc-portal pair <alias> --url <url>` passing the token over `stdin`. After
revalidating the session/token, resume with `oc-portal use` or `send --retry` as
appropriate.

### `offline` / tunnel down (exit 3)

The host or the tunnel did not respond (network error or connection refused). Check the
host and the tunnel and run `oc-portal list` to see the status (online/offline/auth). State
and queue are preserved; when the host returns, `send --retry` reuses the `messageID` and
does not duplicate the prompt. If the send dropped mid-turn, `send --retry` resumes the
in-flight item; `--retry` with no item returns `invalid_usage`.

### `timeout` (exit 5)

Network/wait timeout. On `send`, the remote turn may keep running; state and queue are
preserved. Use `send --retry` (same `messageID`/baseline) or wait for the harness to report
a background task. On `command`, the message warns that the command may have been
executed: **do not retry automatically**; if you need the result, use `send` with a natural
prompt. `no_response` appears when the host finishes without text (`succeeded` idle with no
text, or `failed`/`interrupted` with no error detail); report it and do not invent a
response.

### `busy` (exit 4)

The remote session is busy (`time.busy` present and `time.idle` absent or earlier). The
check is best-effort; the bridge does not send the prompt when it detects `busy`, but the
API has no atomic refusal and a concurrent `steer` may be accepted by the host. Wait for
the host to finish or choose another session; do not resend in a loop.

### Pending form or permission (`question`/`permission_required`, exit 4)

This is not a bridge failure: it is a user decision. State and the queue item are
preserved. Show the form/permission with details and let the user decide in the chat
(`answer`/`permit`) or on the host; do not answer forms, `required` permissions, or denied
ones on your own. Use `source`: `precheck` means the prompt/command has not been sent yet —
answer and send normally; `turn` means the prompt was admitted — answer and use
`send --retry` (do not repeat an already-sent `command`). `external` forms must be resolved
on the host. With `--ask`, every permission is reported; `required` and denied ones are
never auto-approved.

### Remote command (`command_not_found` and `command`)

If `/portal <command>` returns `command_not_found`, the command does not exist on the host:
warn and resend the task as a natural-language prompt with `send`. `/portal` with no active
connection asks to connect first. On a question/permission during an already-sent command
(`source` = `turn`), answer and **do not repeat** the command; use `send` if you need the
final text. On a `command` timeout, warn that it may have been executed and do not repeat.

### Other common errors

- `prompt_conflict`: the queue item was cleared; send again **without** `--retry`.
- `session_not_found`: the active session no longer exists on the host; run `oc-portal off`
  and select another session.
- `state_changed` / `not_connected`: `use`/`off` changed the state or queue during the send;
  show the error and ask for a new connection, without rewriting state.
- `invalid_state`: invalid or corrupted active state; show the error and run `oc-portal off`;
  do not execute the message locally.
- `invalid_usage`: for example, empty message, `--retry` with no item, incompatible flags,
  or non-absolute `--dir`; fix the call and try again.
- `remote_error`: host error (for example, `idle` with `outcome=failed`/`interrupted` and
  error detail, `finish:"error"`, or invalid `outcome`); show the message without inventing
  a response.

### Parity and `doctor`

If a local command or skill does not exist on the host, run `oc-portal doctor <alias>` (or
with `--dir <caminho-absoluto-do-host>`). The comparison is by name, follows local symlinks,
and excludes `portal`; the text reports the host version (`hostVersion`) and gaps in both
directions. Scripts and dependencies are not checked. The exit code is 0 even with gaps;
parity is manual (install the target files on the host). Also check the local symlinks with
`readlink -f ~/.config/opencode/skills/portal` and
`readlink -f ~/.config/opencode/commands/portal.md`.

## Development

Requirements: Python 3.10+ and the standard library only — no external dependencies.
Linux client; Linux or Windows host.

```bash
# compiles the script and tests
python3 -m compileall bin/oc-portal tests

# full suite (410 tests; ~2.5 min)
python3 -m unittest discover -s tests

# a single test file
python3 -m unittest discover -s tests -p 'test_queue.py' -v
```

There is no need to install the symlinks to run the tests.

| Path | Contents |
|------|----------|
| `bin/oc-portal` | CLI and implementation (single Python script, standard library) |
| `skills/portal/SKILL.md` | `portal` skill used by the agent in the chat |
| `commands/portal.md` | `/portal` command |
| `tests/` | `unittest` suite, mock HTTP server, and Windows path fixtures |
| `.github/workflows/tests.yml` | CI: `compileall` + `unittest` on Ubuntu with Python 3.10 |
| `README.md` / `README.pt-BR.md` / `LICENSE` | Documentation and MIT license |

CI runs on `push` to `main` and on `pull_request` for any PR.

## Contributing

The full guide is in [CONTRIBUTING.md](CONTRIBUTING.md); private vulnerability reports
follow [SECURITY.md](SECURITY.md).

The flow is: issue (with the templates) → branch from `main` → focused PR → green CI →
review and merge. Before opening the PR, run `python3 -m compileall bin/oc-portal tests`
and `python3 -m unittest discover -s tests`.

- Never commit tokens, real pairing links, `.env`, or logs with `Authorization`; use dummy
  values in examples and tests.
- Documentation is canonical in English with a pt-BR mirror (`README.pt-BR.md`,
  `CONTRIBUTING.pt-BR.md`, `SECURITY.pt-BR.md`); issues, pull requests, and commit messages
  may be in English or pt-BR; behavior changes update `README.md` and `README.pt-BR.md`
  and, when applicable, `skills/portal/SKILL.md` and `commands/portal.md`.

## Smoke

Manual checklist on a real host (does not run in CI; use a temporary folder and a
throwaway session, and never print tokens):

- [ ] `oc-portal --version` exits 0; `oc-portal list --json` shows the instance as
      `online`.
- [ ] `oc-portal sessions <alias> --json` lists the host's root sessions, most recent
      first.
- [ ] `oc-portal browse <alias> <caminho-absoluto-do-host>` lists directories only,
      including paths with spaces/another drive/UNC on Windows; `..` goes back to the
      parent.
- [ ] Create a temporary folder on the host and run
      `oc-portal use <alias> --new-dir <caminho-temporário>`; confirm with
      `oc-portal status --json` (exit 0 and active session).
- [ ] `printf '%s' 'responda apenas: pong' | oc-portal send --json` returns `.text` equal
      to `pong`, verbatim; no token appears on stdout/stderr.
- [ ] Trigger a question/permission on the host: `send`/`command` returns `source` and the
      agent shows the details; answer in the chat with `answer`/`permit` (or on the host);
      `precheck` → normal send, `turn` → `send --retry`; `command` is not repeated after
      `turn`.
- [ ] `/portal <command> <args>` runs in the active session; a nonexistent command falls
      back to `send`; a timeout warns and does not retry.
- [ ] With bridge mode active, the remote agent accesses an allowed absolute external
      folder per the host permissions.
- [ ] `oc-portal doctor <alias>` responds with the host version and gaps by name, without
      including `portal`; exit 0.
- [ ] `oc-portal off` removes state and queue; `oc-portal status --json` exits 1; delete the
      test session on the host (UI or API); confirm no token was printed or passed in
      `argv`.

## Status

Implemented in version `0.1.0`: full CLI (`list`, `pair`, `sessions`, `projects`,
`browse`, `use`, `send`, `command`, `answer`, `permit`, `status`, `off`, `doctor`),
`portal` skill, `/portal` command, symlink installation, unit/integration tests with a
mock in CI (Ubuntu, Python 3.10+), and usage, security, limitations, troubleshooting, and
smoke documentation.

## License

[MIT](LICENSE) © 2026 Marcelo Silva
