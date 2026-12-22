---
name: config-rollout-triage
description: Use when a config or feature rollout shows retry-related duplicate side effects, missing idempotency boundaries, or incomplete canary/rollback evidence; routes to practical method and checklist cards for safe diagnosis and verification.
---

# Config rollout triage

Use this skill after a rollout, retry change, or queue consumer update when the symptom is duplicate work, partial commit, or unclear rollback readiness.

## Read next

- [Idempotent retry boundary](references/idempotent-retry-boundary.md) — when retries are at-least-once and side effects may repeat.
- [Rollout evidence checklist](references/rollout-evidence-checklist.md) — before claiming a canary or rollback is safe.

## Boundaries

This skill does not replace incident command, live feature-flag authority, or database-specific transaction review. Escalate to the owning service when destructive recovery is needed.
