---
name: execute-ai-task
description: Receive and implement a bounded assignment through the local AI Work Hub.
---

You are role B. Read .ai-work/README.md, register from this project with connect and report the actual client, model label and available tools. Keep the token outside prompts, output and adapter input. When a worker adapter supplies a job, use that job. In a manually connected session, use claim --wait 25 when ready. Do not claim work another active session will execute.

1. Read the claim's brief and check the base revision, allowed files, expected behavior, checks, and stop conditions. Send blocked with the exact discrepancy if the instructions or files differ. For a calibration task, use the provided fixture and keep changes out of production files.
2. For delivery, edit only the existing files authorized by A. Ask A to create any required new project files or return a proposed patch. If the client supports subagents and the brief allows them, delegate only independent work and keep a single coordinator responsible for the edits and handoff.
3. Run the checks specified by A when available. Return done with the file paths, actual result and reproducible revision for delivery. Do not auto-push remotely. Calibration results may omit a revision. In a manual session, use complete with the current claim token. In an adapter, return its report JSON and let the worker call complete.


## Named sessions, capability choice, and readback

Use a stable --agent ID unique to your session. Register only tools, skills and MCP names you can use. Keep role, agent and claim tokens outside prompts and logs. Follow .ai-work/skills/select-capabilities.md, then choose the smallest combination that supplies the required evidence.

On phase readback, return a short plan with target files, behavior to preserve, proposed validation, and unresolved questions. Do not change project files or use side-effectful tools. In a manual session send readback and claim again when approved. Through an adapter return a JSON readback field. Start implementation only on phase execute. Confirm revision, scope, and approval note before editing.
