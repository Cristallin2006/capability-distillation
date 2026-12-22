---
schema: capdist.card/v1
id: "{{id}}"
type: method
title: "{{title}}"
domain: []
delivery: [reference]
maturity: L2
evidence_level: E1
scope: [untested]
signals:
  - "TODO: observable trigger / symptom"
anti_signals:
  - "TODO: when NOT to use this capability"
aliases:
  - "TODO: alternative names / multilingual terms"
preconditions:
  - "TODO: prerequisites and environment assumptions"
verification:
  - "TODO: how to prove the procedure worked"
failure_boundaries:
  - "TODO: known failure modes and scope limits"
counterexamples:
  - "TODO: case that looks similar but is not this capability"
related: []
source_refs: []
status: draft
last_reviewed: "{{date}}"
recheck_when:
  - "TODO: version/build/environment change that invalidates this card"
---
# {{title}}

## When to use

TODO: describe the observable situation and decision this card supports.

## Preconditions

TODO: what must be true before applying the procedure.

## Procedure

1. TODO: first decision/step.
2. TODO: next step and branch conditions.

## Verification

TODO: how to verify the result in the current environment.

## Failure boundaries

TODO: when this fails, what changes the conclusion, and what remains unverified.

## Counterexamples

TODO: nearby cases that are not this capability and should use another card.

## Related capabilities

TODO: link related cards by id.
