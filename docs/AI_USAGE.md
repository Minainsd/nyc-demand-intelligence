# How Claude Code was used and controlled

Claude Code (Anthropic) was used as a pair programmer for this project. This file records how it
was directed, what it was allowed to do, and where its output was checked or corrected, so the
work can be judged on what was verified rather than on what was generated.

## Controls
| Control | Where | Effect |
|---|---|---|
| Standing rules | `CLAUDE.md` | plan before code, hand-checked tests, combiner check, local vs Dataproc labels, no secrets |
| Skills | `.claude/skills/dataproc-run`, `.claude/skills/validate-pipeline` | fixed procedures for cloud runs and validation |
| Cost gate | user approval | every cluster / deploy approved by me; total budget agreed up front ($15) |
| Secrets | `.env` (git-ignored) | Claude never read or printed credentials; it only checked that a variable existed |
| Verification | `tests/`, `scripts/local_checks.py`, hard identities in run reports | "done" means a check passed, not that code ran |

## Workflow per step
1. I describe the goal; Claude proposes a plan (`PLAN.md`) and I approve or change it.
2. Claude writes code plus a hand-checked fixture, and runs it locally (Spark local mode).
3. Only after local tests pass does anything run on Dataproc, through `scripts/dataproc.sh`.
4. Claude reports results with the checks that passed and the caveats; I review before submission.

## Where checks caught problems (examples)
- **Time zone shift:** PySpark converted Python datetimes with the laptop's Chicago time zone
  (tests saw 14:00 instead of 08:00). Fixed by running Spark sessions and tests in UTC. The same
  bug reappeared in the streaming job (forecast hours shifted 5 h) and was caught by the live-vs-batch
  comparison.
- **Overstated slide wording:** a review pass found 3 claims stronger than the evidence
  (e.g. "persisted" for tables built only in-job); they were corrected before submission.
- **Single-node benchmark:** the job "failed" with no Spark error. Instead of retrying, the cause
  was traced to the OS memory killer (`earlyoom`) on the 16 GB node, which became evidence for the
  big-data case.
- **Credential hygiene:** an existing `.env` turned out to hold only a placeholder Atlas URI; Claude
  stopped and asked for a real one instead of guessing.

## What Claude did not do
- It did not choose the research question, the users, or the final conclusions.
- It did not spend money or delete cloud data without my approval.
