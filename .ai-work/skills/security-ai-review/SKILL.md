---
name: security-ai-review
description: Defensively review changed code for security and privacy regressions, with source evidence and narrow verification.
---

Verify the handoff revision and scope. Follow changed trust boundaries and consider authentication, authorization, input parsing, file and network access, credential storage, logging, and sensitive data handling as relevant. Read changed code and existing assertions. Use a configured local scanner or defensive review skill when it supplies additional evidence. Send external tools only data the project and user authorize. Never include credentials or real private inputs in findings.

For each confirmed issue report severity, affected file:line, preconditions, impact, and a concrete remediation. Cite the safe checks or code evidence that support it. Distinguish proven defects, unverified risks, and blocked checks. Report pass, fail or blocked according to the brief, and include the revision. Do not modify source while reviewing.
