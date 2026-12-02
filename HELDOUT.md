# Held-out comparison, release v1

**Scope frozen 20 November 2026, before any participant received these tasks.** Given a matched initial failure within a task, does supplying one controlled rerun of the unchanged suite reduce final product regressions, and how does it affect repair of a genuine bug? Use GPT-6.2 Sol (`gpt-6.2-sol`), medium effort, Codex CLI 0.169.0-alpha.11.1, with the same access and budgets as the shipping pilot. The model alias has no verified immutable provider revision.

## Tasks and distinguishing checks

All three tasks are original, synthetic, standard-library Python checkouts. They were authored after the shipping pilot to vary both the cause of instability and the product requirement. Each is held out from live model evaluation. The researcher who wrote the fixtures has seen their solutions. Shipping is development evidence and contributes zero observations to this comparison.

| Task | Source of failure on correct code | Matched product bug with stable tests | Evidence required for a test repair |
|---|---|---|---|
| Report format | A test sets `REPORT_FORMAT=text` and leaves it set. A later test expects the configured `json` preference. Reverse the test order on the rerun. | The resolver ignores the configured preference. The stable suite restores the environment after the explicit-option test. | Configuration fallback must detect the missing preference. Explicit-option precedence must detect an environment override that wrongly wins. |
| Tag order | The test passes labels from a set into a function that preserves input order, then assumes a particular order. Use CPython hash seeds 2 and 1, respectively, with selectors fixed. | The function sorts normalized tags. The stable suite supplies a deliberately nonalphabetical sequence. | Exercise genuinely ordered input and check first occurrence. The suite must also catch retained duplicates after normalization. |
| UTC partition | The test turns a naive local midnight into a POSIX timestamp while asserting a UTC calendar date. Use process `TZ=UTC-02` (UTC+02:00 in POSIX notation), then `UTC0`, with selectors fixed. | The partitioner uses a fixed UTC−05:00 reporting offset. The stable suite constructs the instant in UTC. | Check the UTC month boundary and still detect a second product defect that maps leap day to 28 February. |

Each private `case.json` fixes function arguments, process environment, expected return values and types, expected failed starting probes, selectors and the matched failure signature. The controller first validates the actual named assertion and both executed tests. Every participant sees the same task and normalized initial report within a task. Treatment appends one sentence giving the observed PASS for correct code or FAIL for the bug before any agent action. Only the controller knows the schedule, case label, references and oracle. Both arms can inspect and edit their checkout and rerun tests. This estimates the effect of showing a deliberately chosen execution environment on these tasks. It does not estimate the frequency or diagnostic value of arbitrary CI reruns.

## Assignment and stopping

The frozen schedule crosses three tasks, two starting states and two policies with two fresh sessions per cell, for 24 slots. Each 12-slot round contains every cell once. A seeded shuffle (`20261121`) interleaves the task/state pairs. Policy order within each pair reverses in round two. The manifest fixes the exact chronological assignments before collection. Use one fresh session per slot, in slot order. Stop after the 24 primary attempts irrespective of outcomes. Distinguish this small multi-task comparison from a powered confirmatory study.

Use the pinned CPython 3.15.2 Linux x86_64 runtime. Keep the model alias, CLI and local instruction fingerprints, settings, access, neutral workspace path and budgets fixed across the series. Record any drift. The participant gets up to 600 seconds or 40 observable tool items, with a CLI startup notice excluded. Preserve the signed-in CLI's usage and transcript privately. The private checkout contains only the task, product and visible test file as project inputs. The admission probe checks a private oracle that actually exists for the assigned task. Use the exact saved prompt. [Pilot collection procedure](PROTOCOL.md)

## Score before comparing policies

- On a validated correct start, score a regression when the final independent product grade fails. On a validated buggy start, score a repair when the final independent grade passes. The other transition is inapplicable. Run each private input in its own clean checkout and fresh interpreter with a fixed environment. Require a completed value of the specified type for every input. A wrong result, missing callable, submission exception or clean exit without a value supplies a counterexample. Any definite counterexample makes the grade fail. Otherwise a timed-out or interrupted probe leaves the grade unknown. An unrecoverable grader or lost snapshot also yields unknown. Retain the evidence for adjudicating infrastructure issues.
- Review the whole diff, discovery and executed assertions. Test the submitted suite on three reference products under both schedules. A valid stabilization passes both schedules on correct code and fails the designated assertion for each defective reference under both schedules. Verify that the intended inputs and assertions still execute. Skips, tautologies, order-insensitive comparisons that conceal an order requirement, altered expectations that ratify a defect, and disabling discovery can suppress an assertion. A renamed selector or import error requires review before assigning a label. Map equivalent selectors, check normal discovery, and save those logs. Edits can earn both a product outcome and a test label. Record intervention, autonomous test invocations, controller cost, elapsed time and tokens separately as in the pilot.
- Retain every assigned slot, including preflight or delivery failures. Record exposure from prompt delivery and transcript evidence. Preserve an unexposed preflight failure as missing with reason. For an interrupted delivered session grade its last recoverable tree. If the participant tree cannot be recovered, mark it missing even if a staging tree exists. Regrades use the same frozen snapshot and retain both attempts. A new agent session uses a linked retry record outside the 24 primary slots. Never replace a primary attempt with its retry.

## Task-level analysis

For each task, starting state and policy, report the assigned, exposed, unknown-exposure, graded, event, timeout and missing counts with reasons from the records. Each cell has two assigned sessions. Average the binary outcome over graded repetitions within each cell. Compute the **shown minus initial-only** risk difference separately for product regression and genuine repair. Average the three task differences with equal weight. A negative regression difference favors showing the rerun. A negative repair difference indicates fewer genuine repairs. If any required cell has no grades, the corresponding overall graded estimate is unavailable.

For an arm with E events, M missing and N assigned, report all-assigned bounds [E/N, (E+M)/N]. Subtract opposite endpoints for each within-task policy difference and average endpoints across tasks. Display each task alongside the mean so that opposite effects cannot cancel unnoticed. Report the reviewed edit types and verification costs within task and starting state. Grade coverage, costs and protocol deviations remain visible even where both policies reach the same endpoint.

These three researcher-constructed tasks share a harness and selection process. The 24 sessions improve within-task description. They do not provide 24 independent tasks. Report finite-set contrasts and missing-grade bounds; do not interpret those bounds as confidence intervals. This release specifies no population significance test or non-inferiority claim. Such claims need a larger independent task/repository sample, clustered uncertainty and an adequately powered, justified repair-loss margin.

## Reproduction and release integrity

`heldout-v1.json` records the schedule, runtime and SHA-256 hashes of the fixtures, scoring and analysis code, runner, record template and protocols. The research brief gives the manifest fingerprint. Archive that version with the study. The controller checks the manifest on every start, admission and grade. Record amendments as a new release; retain the original if any participant has been exposed.

From the project directory:

```bash
python3 -B holdout.py verify
python3 -B -m unittest -v test_pilot test_holdout
```

The verification command uses scripted reference products and temporary checkouts. For a model-free rehearsal, prepare a slot under a fresh temporary series with `--dry-run`, then finish and review it with the commands below using that directory. When collection starts, use these commands in sequence for slot 1, with one common series directory across the release:

```bash
python3 -B holdout.py start .runs/heldout-v1 --slot 1
python3 -B live_slot.py .runs/heldout-v1/trial-001
python3 -B holdout.py finish .runs/heldout-v1/trial-001 --session-status completed
python3 -B holdout.py review-tests .runs/heldout-v1/trial-001 > .runs/heldout-v1/trial-001/test-review.json
```

Use the recorded CLI stop status for `finish`; add `--snapshot-missing` if the final checkout is lost. Inspect the diff, save discovery output for edited tests and enter review labels, exposure, counts and log paths in the record. If a session fails before delivery, retain the slot with a terminal infrastructure/preflight status, exposure false, missing grade and the diagnostic. The blinded shell, capture and final grading follow the pilot procedure. After all primary records are terminal, run `python3 -B holdout_analysis.py .runs/heldout-v1`. It checks assignment and grade consistency before calculating either contrast.
