---
description: Runs a command in the remote session connected via portal
---

Load the `portal` skill and follow its process.

The user invoked `/portal` with: $ARGUMENTS

If there is no active connection, explain and offer to connect. Otherwise, treat the
first token as the remote command name and the rest as arguments; execute it with
`oc-portal command` and respond only with the final text.
