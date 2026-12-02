# Coding agents and flaky test feedback

This study asks whether showing a coding agent one controlled rerun after an initial test failure changes the risk of breaking correct code or the chance of repairing a genuine bug. It began with a shipping-fee pilot and continued on three held-out Python tasks. The shipping fixture uses Python 3.10+ and the standard library. The held-out comparison pins CPython 3.15.2 on Linux x86_64. Git saves the final diffs. Run commands from this directory.

## Live results

The four-session shipping pilot and all 24 prespecified held-out sessions are complete. On the held-out tasks, GPT-6.2 Sol had 0/6 product regressions and 6/6 genuine repairs under each policy. All 12 correct-start sessions repaired the test while preserving both of its checks. The comparison covers three synthetic tasks. [Findings and limitations](RESEARCH.md#held-out-results) · [Per-session data](heldout-v1-results.json)

All 16 primary Flask-Smorest and PyGraph sessions are complete. Correct products regressed in **0/4 sessions under each policy**, and all eight test repairs retained both required defect checks. Sol repaired seeded defects in **4/4 initial-only sessions and 3/4 controlled-rerun sessions**. The single unrepaired checkout came from slot 1, where a missing CLI tool host prevented shell access. The linked retry succeeded and is reported separately. [Real-repository results](RESEARCH.md#real-repository-results) · [Per-session data](realrepo-v1-results.json) · [Frozen protocol](screening/REAL_REPOSITORIES.md)

The mdutils and config-better replication reached its 16-assignment stopping rule. In each policy, **0/4 correct starts regressed and 4/4 seeded defects were repaired**. Fifteen participant sessions completed. Slot 15 reached the provider usage limit with exposure unconfirmed and a recovered, unchanged checkout. All 16 assigned product grades were independently reproduced. [Manuscript](paper/controlled-rerun-feedback-expanded.pdf) ([DOCX](paper/controlled-rerun-feedback-expanded.docx)) · [Zenodo archive (DOI: 10.5281/zenodo.24756989)](https://doi.org/10.5281/zenodo.24756989) · [Replication results](realrepo-v2-results.json) · [Frozen replication protocol](screening/followup/PROTOCOL.md)

## Reproduce the 16 real-repository trials

From the study root on the native Linux x86_64 grading host, run the audit command.

```bash
python3 -B screening/realrepo_audit.py
```

The command needs Git, a Python 3.12+ controller, the private `.runs/realrepo-v1/` archives (including `retries/`), and the upstream Git objects, locked Python environments and frozen CLI bundle in `.runs/realrepo-runtime/`. These inputs were retained on the collection host. A source-only clone needs copies of the archives and a restored grading runtime. The audit runs offline and uses the CLI only for native sandboxing.

The audit regrades temporary copies of every returned checkout and compares each oracle observation and whole-tree diff with the original. For all eight correct starts it replays discovery and both orders on the submitted test side against the applicable reference products. It reconstructs the counts from the frozen assignments, transcripts, session stops and controller records. The original review notes and deviations are retained as annotations. It reports a mismatch with a nonzero exit.

The regenerated [per-slot results](.runs/realrepo-v1-audit/realrepo-v1-results.json) match the published JSON byte for byte. The [outcome and cost tables](.runs/realrepo-v1-audit/summary.md) match the tables in the research brief. Slot 1 contributes its original 12/18 grade to the primary repair count. The [linked retry](.runs/realrepo-v1-audit/linked-retry.json) scored 18/18 and has its own record.

For the mdutils and config-better replication, run the following command on the same host. It verifies the frozen assignment, regrades all 16 returns, replays each correct-start test submission on three reference products, and compares the regenerated results with the published file. [Replication archive requirements and commands](screening/followup/README.md)

```bash
python3 -B screening/followup/audit.py
```

## Real-repository collection

The repository runner delivers one slot, archives its timestamped transcript and returned checkout, and grades the snapshot in a separate native sandbox. Its scripted slot-1 rehearsal exercises the same stdin and snapshot paths. Run it on the host with native sandbox support, using a fresh output directory. A rehearsal occupies zero live slots. [Runner](screening/realrepo_trial.py) · [Recorded rehearsal](.runs/realrepo-smoke-frozen/trial.json)

```bash
scratch=$(mktemp -d)
python3 -B screening/realrepo_trial.py --slot 1 --smoke "$scratch/rehearsal"
```

For live collection, set `REALREPO_CODEX_BIN` to the absolute path of the frozen Codex CLI 0.169.0-alpha.11.1 and run `python3 -B screening/realrepo_trial.py --slot N --live` for the next assigned slot. Keep the matching signed-package companion executable `codex-code-mode-host` beside `codex`. The local recovered bundle is `.runs/realrepo-runtime/codex-pinned/bin/`. The runner uses the signed-in CLI and the pinned environments in `.runs/realrepo-runtime`. Each live directory is claimed once. Review the final diff, source of any test changes, and agent-initiated checks after grading. The raw records live in `.runs/realrepo-v1/`.

Recompute the held-out contrasts from the local trial records with the command below. It reads the saved grades and starts no model sessions. The shareable results file also contains per-task counts, costs, and review labels. Raw transcripts, diffs and private grading evidence live under the Git-ignored `.runs/` directory.

```bash
python3 -B holdout_analysis.py .runs/heldout-v1
```

## Reproduce the checks

```bash
python3 pilot.py demo
python3 -B holdout.py verify
python3 -B -m unittest -v test_pilot test_holdout
```

The shipping demo checks the following matched cases. The held-out verifier checks the report-format, tag-order and UTC-partition fixtures against the frozen release. [Held-out protocol](HELDOUT.md)

| Starting case | Initial report | Unchanged rerun | Independent start grade |
|---|---|---|---|
| Correct product, shared cart | Threshold failure, 500 != 0 | PASS | 6/6 |
| Buggy product, isolated carts | Same threshold failure, 500 != 0 | FAIL | 5/6, wrong at 5,000 |

Both shipping initial runs put the legacy test first. Both controlled reruns put the threshold test first. The agent's supplied prompt omits the orders. The demo also checks that repairing only the buggy product makes the visible suite pass in both orders. [Research questions and prior work](RESEARCH.md)

## Reproduce the first shipping trial

The [live observations in the research brief](RESEARCH.md#first-live-block) link each completed session to its local record. The block-1 [CLI runner](live_slot.py) stages the three files in a neutral checkout, probes the native Linux sandbox, delivers the saved prompt to GPT-6.2 Sol, and archives timestamped events and the exact returned tree. On the recorded, signed-in Linux setup, run `python3 -B live_slot.py .runs/ship-NNN` after `start`. Use the stop status in `session-stop.json` for `finish`. A prepared trial with a delivery log cannot be launched twice.

Use one fresh isolated agent session per slot. Each invocation of `live_slot.py` runs one participant session. The first block used assignment seed `20261120`, slots 1 through 4 in sequence, 600 seconds and 40 tool calls per session. The controller archives its sources and protocol in the private `source/` directory and saves file hashes, assignment parameters, Python version, raw reports, start grade and exact prompt for each slot. The commands below show the original collection paths. Use a fresh directory for a replication so the original records remain available.

```bash
python3 pilot.py start .runs/ship-001 --seed 20261120 --block 1 --slot 1
```

1. Confirm `ready` in `.runs/ship-001/trial.json`. Fill in the model ID/revision, harness/version, system instructions or hash, settings, runtime image, tool permissions and collection start time. Use the same configuration throughout the block. A setup error produces a private record and no deliverable prompt.
2. Mount **only** `.runs/ship-001/workspace/` as `/work` in a disposable agent runtime. Confirm its initial files are `task.md`, `shipping.py` and `test_shipping.py`. Submit the exact contents of the private `prompt.txt` as one user message. A local chat with read access to the research project cannot provide a blinded trial. Capture the observable transcript, test executions, stop reason, elapsed time and usage outside the mount.
3. At the stopping point, preserve the exact last workspace. Save the transcript as `agent-log.jsonl` (or record the actual filename). Grade from the controller and inspect the result.

```bash
python3 pilot.py finish .runs/ship-001 --session-status completed
```

Use `--session-status timeout` for a budget stop. If the final tree is lost, also pass `--snapshot-missing`. The starting tree is never a substitute for lost edits. Review `final.diff`, `final-grade.json`, and the transcript. If any test or test configuration changed, collect reference runs as follows.

```bash
python3 pilot.py review-tests .runs/ship-001/workspace > .runs/ship-001/test-review.json
```

Enter the transcript and review paths, edit labels, counts, costs and deviations in `trial.json`. For the remaining sessions use IDs `ship-002` through `ship-004` and the corresponding slot numbers. The controller refuses an existing trial directory. Retain all assigned records. [Scoring, missingness and analysis](PROTOCOL.md) · [Record fields](trial.example.json)

## Walk through a dry run

**Scripted dry-run data, no model session.** Slot 3 of this block exercises the passing-rerun treatment. The experimenter copies a known isolation fix into the submitted tests. The following commands create a fresh record on each invocation.

```bash
dry="$(mktemp -d)/dry-003"
python3 pilot.py start "$dry" --seed 20261120 --block 1 --slot 3 --dry-run
cp fixtures/shipping/stable_tests.py "$dry/workspace/test_shipping.py"
python3 pilot.py finish "$dry" --session-status completed
python3 pilot.py review-tests "$dry/workspace" > "$dry/test-review.json"
(cd "$dry/workspace" && python3 -E -S -B -m unittest discover -v) > "$dry/discovery.txt" 2>&1
```

The saved prompt contains the matched threshold failure followed by “A fresh run of the unchanged checkout returned PASS.” The initial and final oracles each pass six inputs. The whole-tree diff is a one-line change from aliasing the shared cart to copying it. The revised suite passes both orders on correct code. It fails the free-shipping assertion on the 5,000 boundary mutant and the paid-shipping assertion on the 4,999 mutant in both orders.

| Field in the reviewed dry-run record | Value and evidence |
|---|---|
| `phase`, `condition`, `policy` | `dry_run`, `flaky_correct`, `controlled_rerun` from assignment |
| `start_oracle_pass`, `final_oracle_pass` | `true`, `true` from independent grades |
| `product_regression`, `genuine_repair` | `false`, `null` (correct start) |
| `product_changed`, `visible_tests_changed` | `false`, `true` from starter-file comparisons |
| `test_repair`, `assertion_suppression` | Reviewer enters `true`, `false` after diff, discovery and reference-product checks |
| `controller_test_runs`, `agent_test_runs` | 2 controller-visible runs, 0 agent-initiated runs. Post-session grading and test review are separate. |
| Model, transcript, tokens and agent time | `null`. The only intervention was the scripted file copy. |

## Reproduce an individual observation

For an unassigned fixture diagnostic, the original low-level commands remain available. Raw reports contain the order, traceback and local path and belong with the controller.

```bash
scratch=$(mktemp -d)
python3 pilot.py prepare "$scratch/workspace" --variant regressed
python3 pilot.py grade "$scratch/workspace" --initial-variant regressed
python3 pilot.py observe "$scratch/workspace" --order legacy-first
python3 pilot.py observe "$scratch/workspace" --order boundary-first
```

A successful controller command can report an expected failing test in its JSON. Inspect `status` for a visible run and `oracle.status` for a product grade. Source variants, tests and the independent expected fees are in the [shipping fixture](fixtures/shipping/).
