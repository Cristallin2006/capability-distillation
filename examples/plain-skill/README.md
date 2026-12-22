# plain-skill example

`target/` is an ordinary skill package (`SKILL.md` + `references/` + `.capdist/`):

- `target/SKILL.md`: skill entry and routing;
- `target/references/idempotent-retry-boundary.md`: method card with front matter;
- `target/references/rollout-evidence-checklist.md`: checklist card;
- `target/.capdist/adapter.yaml`: plain-skill adapter config;
- `target/.capdist/evals.yaml`: positive and negative retrieval queries;
- `source-ledger.yaml`: example private-ledger entries referenced by `source_refs`.

Run from the repository root:

```sh
python3 scripts/cdistill.py lint --config examples/plain-skill/target/.capdist/adapter.yaml
python3 scripts/cdistill.py eval --config examples/plain-skill/target/.capdist/adapter.yaml
python3 scripts/cdistill.py build --config examples/plain-skill/target/.capdist/adapter.yaml
```
