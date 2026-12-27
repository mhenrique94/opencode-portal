---
name: portal
description: >-
  Use when the user wants to connect this chat to another OpenCode instance, send
  messages to a remote session, run a remote slash command, list remote
  sessions/projects/folders, or disconnect. Triggers: "conecte ao desktop",
  "conecte ao <alias>", "portal", "modo remoto", "desconecte", "connect to desktop",
  "connect to <alias>", "remote mode", "disconnect".
---

# Portal — remote bridge

This skill connects the current chat to a session open in another OpenCode instance.
The host does the work; this chat only sends messages and shows the final text.

## Connection

1. Run `oc-portal list --json` and present a numbered table with alias, hostname,
   version, and status (online/offline/auth). Ask the user to choose an instance.
2. Run `oc-portal sessions <alias> --json` and present the root sessions, most recent
   first, with id, title, directory, and last use. Include the option to create a new
   session.
3. For a new session, show `oc-portal projects <alias> --json` (5 recent) and the
   "other folder" option. Navigate with `oc-portal browse <alias> <path> --json`, using
   `parent` to go back (`..`), or accept an absolute path typed by the user.
4. Finish with `oc-portal use <alias> <sessionID>` or
   `oc-portal use <alias> --new-dir <path>`; use `--ask` when the user wants to review
   every permission. When retrying a new session, use
   `oc-portal use <alias> --new-dir <path> --retry`.
5. When pairing, show the chosen URL/hostname and ask for confirmation before using the
   token. Never print the token.

## Bridge mode

- For each regular user message, run `oc-portal send --json`, with the text via a
  temporary file or `stdin`; never pass the text in `argv`.
- Show only the `.text` field, verbatim, with no prefix, summary, or local comment.
- The only allowed local feedback is `processando…` and, if there is already a send in
  flight in the same chat, `na fila…`.
- Do not use local tools to perform remote work.
- With `--ask`, warn that permissions will be reported for a decision.

## Remote commands

- `/portal <name> <args>` becomes `oc-portal command <name> <args> --json`.
- If the host responds `command_not_found`, warn that the command does not exist there
  and resend the task as a natural-language prompt via `send`.
- Slash commands typed without `/portal` remain local (for example, `/implement`).

## Forms/permissions

- On `question`, render the form in a guided way: title/description, options with
  labels, single or multiple selection, `required`, `options`/`custom`, `when`/`hidden`,
  and default.
- Ask the user and assemble the answer with the exact keys/values. If the decision is
  made in the chat, run `oc-portal answer <formID> --session <id>` with the JSON over
  `stdin`.
- On `permission_required`, show the action and resources. If the user decides in the
  chat, run `oc-portal permit <requestID> --decision once|always|reject`.
- `required` permissions and denied requests are never auto-approved, even with
  `auto:true`; they always require an explicit decision.
- Never answer or decide on your own. Use `error.source`: `precheck` → answer and send
  normally; `turn` → `send --retry`. For `command`, do not repeat it if it was already
  sent.
- `external` shows the URL and instructs the user to resolve it on the host.

## Disconnect

- "desconecte" or "leave remote mode" → run `oc-portal off` and confirm.
- `off` works even with a `send` in progress and clears the local queue.

## Error playbook

- `offline`/`timeout`: state and queue preserved; retry with `send --retry`.
- `unauthorized`: offer a new `pair`; do not delete the token.
- `session_not_found`: `off` and ask for a new session.
- `state_changed`: the session or queue changed (probably `use`/`off`); show it and ask
  for a new connection, without rewriting state.
- `busy`: do not resend; ask to wait or choose another session.
- `prompt_conflict`: the item was cleared; send again without `--retry`.
- `invalid_state`: show the error and instruct `off`; do not execute locally.
- `invalid_usage`: `--retry` with no item or empty message; explain and ask for a new
  send.
- `question`: show the guided form; the user decides in the chat (`answer`) or on the
  host; `precheck` → normal send; `turn` → `send --retry`; never answer on your own.
- `permission_required`: show action/resource; the user decides in the chat (`permit`)
  or on the host; `precheck` → normal send; `turn` → `send --retry`; never decide on your
  own.
- `no_response`: report it; do not invent a response.
- `command_not_found`: fall back to a natural-language prompt.
- `command` with timeout: warn that the command may have been executed; do not retry
  automatically.
- `command` with `question`/`permission_required`: if `source` is `precheck`, run the
  command after the answer; if it is `turn`, do not repeat it; if needed, continue with
  `send` as a natural-language prompt.
- Any other error: show `error.message` and do not execute the task locally.

## Long-running tasks

- Run `send` in the harness background and report `.text` when it completes; warn before
  the remote task is started.
- If a send is already in flight, the message enters the local queue; the harness can run
  the second `send` in the background.

## Security

- Never print the token, never use `cat` on the token file, and never pass the token in
  `argv` (including `--url`).
- The pairing link is a single-use credential: generate it on the spot and do not reuse it.
- Links and tokens enter via `stdin`; the token is stored in a file with mode `0600`.

## Parity

- Run `oc-portal doctor <alias> --json` when a command fails or when the user asks what is
  missing on the host.
- The comparison is by command/skill name; dependencies and scripts are not checked.
