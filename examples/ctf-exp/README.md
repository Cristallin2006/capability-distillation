# ctf-exp example

`fixture-target/` is a minimal DSH-CTF-Mode-Exp-like target:

- `skills/pwn-exploit/references/example-object-array-negative-index.md`: target-native Markdown body;
- `metadata/example-object-array-negative-index.yaml`: sidecar metadata (kept outside the target repo in real usage);
- `fixture-target/method-library/method-index.json`: generated index entry;
- `fixture-target/plugins/analysis-memory/knowledge-catalog.json`: catalog entry (short id, as in the real library);
- `fixture-target/tools/install-manifest.json`: manifest path;
- `evals.yaml`, `source-ledger.yaml`, `adapter.yaml`.

`adapter.yaml` points at the fixture with `root: fixture-target`. Run:

```sh
python3 scripts/cdistill.py lint --config examples/ctf-exp/adapter.yaml
python3 scripts/cdistill.py eval --config examples/ctf-exp/adapter.yaml
python3 scripts/cdistill.py build --config examples/ctf-exp/adapter.yaml   # dry-run
```

## Adapting the real DSH-CTF-Mode-Exp

Copy `adapter.yaml` as a starting point:

- set `root` to the method-library checkout;
- point `sidecar_dir` to a private/external metadata directory with `file:` sidecars for the cards you review;
- set `eval` and `private_ledger` to private files;
- keep `catalog`, `manifest`, `method_index` on their target paths;
- run `lint`/`build` dry-run first; `build --apply` only merges catalog/manifest/registry. Python alias maps, method-index, test counts and host refresh are target-owned `post_apply_actions`.

The opt-in integration test runs read-only against a real checkout:

```sh
CAPDIST_REAL_EXP=/path/to/DSH-CTF-Mode-Exp python3 -m unittest tests.test_real_exp -v
```
