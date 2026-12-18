## Context
Herdr 0.9.5 appends tabs and exposes tab.move only over its socket.

## Goals / Non-Goals
Change only the two existing shortcuts. Leave other tab creators alone.

## Decisions
Disable the built-in binding and use one shell command for both keys. Resolve the helper beside the linked config. Use Herdr's active workspace and tab IDs, let the server choose the working directory, and move only the returned ID using list order.

## Risks / Trade-offs
Creation and movement are separate. If the source disappears or moving fails, keep the new shell open. Concurrent reorders can change the insertion point.
