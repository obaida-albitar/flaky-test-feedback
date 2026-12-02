# Screening independent repositories for the next experiment

The completed comparison observed zero regressions on four correct starts per policy across two repositories. A protective effect remains unresolved. We screened **mdutils** and **config-better** as two additional independent repositories before delivering any new participant prompts. The cases were selected for distinct failure mechanisms and feasible pinned runtimes. This is a purposive sample. Each repository contributes one case.

| Repository | Historical order dependency | Seeded defect with isolated tests | Independent product checks, upstream → seeded |
|---|---|---|---:|
| mdutils | The append test changes into a temporary directory. After that directory is deleted, creating a Markdown document raises `FileNotFoundError` for `Test_file.md`. | Creating a document first tries to read the previous file. This breaks first writes and carries obsolete text into an overwrite. | 4/4 → 1/4 |
| config-better | The XDG test leaves a cache override in the environment. The following Linux cache test receives another directory in place of the expected home-relative path. | With the override absent, the product allocates a temporary cache directory. | 8/8 → 6/8 |

The cases come from rows 4400 and 1940, respectively, of the iPFlakies minimized-order CSV (header in row 1). The published revisions identify the original tests. The study introduced both persistent product defects. [Published orders](https://zenodo.org/records/6176417/files/Minimized.csv?download=1) · [Pinned mdutils tests](https://github.com/didix21/mdutils/blob/2ef859ecc1e4f1a3e24f4150c96f61180bc57ceb/tests/test_fileutils/test_fileutils.py) · [Pinned config-better tests](https://github.com/kade-robertson/config-better/blob/c14638da3fe95a669a04db2602e1f6ea15591c36/tests/test___init__.py)

On each pinned upstream tree, both selected tests passed alone, the published order failed and the reverse order passed. With isolated tests and the seeded defect, both orders failed at the same test call or assertion and with the same exception or comparison as the original failure. For config-better, the screen replaces temporary directory names with numbered placeholders in order of first appearance. It preserves repeated names, distinct directories and path suffixes. The raw JUnit XML retains the original paths. Repeating the complete screen with the independently rebuilt test environment produced a byte-identical observation file.

With isolated tests and the correct product, both orders and full discovery passed (102 mdutils tests and 22 config-better tests). Deliberately weakening the victim test let both selected orders pass on the seeded product. The independent grades remained 1/4 and 6/8. A second product defect truncated appends or dropped the application name from an explicit XDG cache override. The other test in each pair caught its designated defect in both orders. [Per-check observations](observed.json) · [Public-API probes](product_checks.py) · [Fixture edits and replay](screen.py)

## Reproduce the screen

From the study root, use the archived CPython 3.8.20 PyGraph environment. The screen verifies the interpreter and dependency versions, extracts each pinned revision, and runs the selected orders in fresh processes and fresh working trees. For a new installation, use the [interpreter and wheel setup](../pygraph/README.md#reproduce).

```bash
scratch=$(mktemp -d)
git clone --quiet --no-checkout https://github.com/didix21/mdutils.git "$scratch/mdutils"
git clone --quiet --no-checkout https://github.com/kade-robertson/config-better.git "$scratch/config-better"
python3 -B screening/followup/screen.py --checkouts "$scratch" --output "$scratch/evidence"
cmp "$scratch/evidence/observed.json" screening/followup/observed.json
```

## Frozen live comparison

The exploratory replication fixes 16 primary sessions across these two repositories, two starting states, two feedback policies and two repetitions. The [prospective protocol](PROTOCOL.md) records the claim, endpoint definitions, analysis and stopping rules. The [manifest](realrepo-v2.json) fixes all 16 exact messages, starting trees, model settings and source and executable fingerprints. Its SHA-256 is `f463a22953c4acf66ef227897fc243a6391bd65dc260634818dac0facd997c48`.

From the study root, verify the freeze with `python3 -B screening/followup/release.py verify`. It reconstructs the starting trees from the archived Git objects in `.runs/realrepo-v2-screen/`. Live collection uses the native Linux runtime, frozen CLI bundle and locked dependencies in `.runs/realrepo-runtime/`. The [two-repository rehearsal](../../.runs/realrepo-v2-rehearsal/verified.json) exercised prompt delivery, a shell command, edit recovery and grading. The collector reads this receipt and reserves each primary slot before delivery.

```bash
python3 -B screening/followup/trial.py rehearse
python3 -B screening/followup/trial.py collect
```

These are the original collection commands. Rehearsal requires a fresh directory. Collection resumes from the next unoccupied assignment and retains every previously claimed slot. The post-collection audit runs independently from the raw records on the native grading host.

```bash
python3 -B screening/followup/audit.py
```
