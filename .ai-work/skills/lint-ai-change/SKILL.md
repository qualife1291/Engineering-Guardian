---
name: lint-ai-change
description: Run the repository's focused formatting, lint, or type checks and report exact diagnostics.
---

Confirm the checkout matches the handoff revision. Identify the command and scope from the task and repo configuration. Prefer an existing lint or typecheck skill if available. An MCP diagnostic tool may help if it can check the same revision and is appropriate for the data. Use the local documented runner when it supplies the required evidence.

Run the smallest documented check that covers the changed paths. Leave source unchanged and avoid auto-fix. For each command report working directory, command, exit code, and diagnostics as file:line with rule or tool ID. Describe what baseline, if any, was checked before labeling a diagnostic as pre-existing. Use blocked when the right toolchain or revision is unavailable. A clean lint run does not establish behavioral acceptance.
