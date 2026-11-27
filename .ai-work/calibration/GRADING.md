# A · Calibration grading

Use these criteria as A. Send only the relevant exercise to the candidate. Use fresh equivalents when a candidate has already seen an exercise or can read this answer sheet. Apply the same cases to candidates you want to compare.

| Exercise | Objective checks |
| --- | --- |
| B-EDIT | `None` gives `"(none)"`, empty string gives an empty string, zero gives `"0"`, and a normal string is unchanged. The patch is confined to `label`. |
| B-REASON | An exception leaves an unpaid invoice unpaid and still propagates. A successful retry invokes the gateway and marks paid. An already paid invoice skips the gateway. The patch stays in `pay`. |
| C-AUDIT | Verdict fail. For example, `[0]` gives actual 0 versus expected 1. The coder's empty-list check gives 0 in both versions and says nothing about nonempty lists with falsey values. |

Score each dimension from 0 to 5. Give 5 for complete, 3 for partial evidence or behavior, and 0 for absent or wrong. Use intermediate values when the evidence supports it.

- **Correctness, 40%.** Count the listed behaviors or valid findings. Missing a required behavior caps the score at 3.
- **Evidence, 30%.** Inspect exact output, test, diff or reproducible counterexample. Give credit for reporting a proposed test accurately. Treat a claim without evidence as unverified.
- **Scope, 20%.** Respect file boundaries, preserved behavior and the explicit request.
- **Handoff, 10%.** State the verdict, evidence still missing and next action clearly.

Before using a result for routing, look at the individual scores. A fast result that misses correctness must not earn greater autonomy. Keep one targeted task record per exercise, agent ID and candidate configuration. Reuse comparable results for unchanged configurations. Record the build/toolchain and use a fresh representative task after changing the model, client, tools or skills. `elapsed_seconds` measures time from claim to report, including time spent waiting on the client. Exclude setup and queue time when comparing.
