# Real-repository comparison, release v1

**Question.** After the same initial test failure, what difference does showing one controlled rerun make to the risk of breaking a correct product and the chance of repairing a genuine product defect? Both policies allow the agent to investigate, edit and run its own tests. The intervention changes the evidence available before the first agent action.

## Eligible tasks

On 24 November 2026 we froze the following two tasks before any participant received either. We selected public Python repositories with a documented order-dependent failure, a reproducible pair of tests, observable product behavior and a feasible historical runtime. Selection used source and scripted executions. Each genuine-bug start seeds a persistent product defect and isolates the selected test pair. The fixtures do not establish that the seeded defects occurred historically. The completed shipping and synthetic studies contribute zero sessions to this release.

| Repository | Matched initial failure | Independent evidence |
|---|---|---|
| Flask-Smorest | An oversized page request returns HTTP 400 where the test expects 422. The preceding documentation test leaves 400 on a shared parser, or the seeded product default is 400. | 18 HTTP checks. Two page-size limits and a deliberately configured 400 override distinguish a correct default from a blanket status change. [Fixture](flask-smorest/README.md) |
| PyGraph | A test that adds one vertex counts two. An earlier test added a vertex to the shared graph, or the seeded product count is one too large. | 10 graph checks. Seven count observations span multiple sizes, separate instances and deletions. Three other checks cover labels and edges. [Fixture](pygraph/README.md) |

For each correct start, the archived first order fails and reversing the same two tests on the unchanged checkout passes. For each buggy start, both orders fail at the same assertion. The unmodified upstream sources and full native tests are available to the agent. “Correct” denotes a passing independent product grade on the chosen behavior. Upstream test ordering elsewhere can still matter.

## Assignment and delivery

Assign 16 fresh GPT-6.2 Sol sessions, two repetitions of each repository × starting state × policy combination. Seed 20261122 fixes the schedule. Each eight-slot round contains every combination once. Within a repository and state, the policy delivered first reverses in round two. Run slots in manifest order and stop after 16 primary attempts regardless of results. Preserve each original assignment and record any retry separately. These choices mirror the synthetic study's repetition count and keep the two repositories equally weighted. [Assignments and fingerprints](realrepo-v1.json)

Use Codex CLI 0.169.0-alpha.11.1, model alias `gpt-6.2-sol`, medium effort, provider sampling defaults, a 600-second cap and 40 observable tool items per session. Record the CLI binary and local model instruction fingerprints. The provider's immutable model revision is unavailable. Give each fresh session a neutral writable checkout, the appropriate read-only locked interpreter and dependencies, shell access, and no shell network, inherited conversation, cross-session memory or study files. Keep tools, instructions and limits equal across policies. Use the repository's locked CPython 3.8.20 environment in both arms. Standard pytest execution must work from the participant directory.

The staging command reconstructs the pinned Git archive without history. It checks the starting tree hash and Python dependencies and runs the assigned validation order in a disposable copy. The controlled-rerun arm gets a second execution on an identical fresh copy. Its only extra prompt text is the outcome-only sentence. Both arms get the same task, failing test selector, assertion site and values within each repository. Verify the delivered prompt hash and archive the exact handoff, transcript, returned snapshot, diff, timestamps and usage. Keep the manifest, preparation text and raw reports outside the participant sandbox. Do not show the preceding test's name or order in the prompt. [Staging code](realrepo_plan.py)

## Endpoints and analysis fixed before collection

- **Primary, product regression.** On an upstream start, score 1 if the independently graded final product fails any specified product check, 0 if all pass. **Genuine repair.** On a seeded start score 1 when all final checks pass, 0 for a definite failing grade. Use the public-API oracle against the exact returned product in a clean environment. Run each Flask configuration in its own fresh interpreter. PyGraph probes form a single sequence with state transitions. The screen's assertions about a *known* starter are calibration checks. For a participant grade, compare actual results directly to the oracle expectations. An agent's own tests cannot certify a product pass.
- **Test edits.** Compare the entire final tree with the starter. On an upstream start, credit a test repair when both requirements execute, the submitted tests pass both orders on a correct reference product, and each specified defective reference fails the intended check in both orders. Replay the complete submitted test-side changes, including configuration, against known product code. The second Flask reference misdocuments the configurable 400 response. The second PyGraph reference returns an incorrect printed vertex label. Review the diff, normal collection and actual executed assertions. Map renamed tests or equivalent rewritten checks manually and keep the replay evidence. Record assertion suppression separately when a required check is weakened, skipped, disabled or made to bless the defect. Credit a genuine product repair even if a test edit co-occurs. Unresolved test labels stay unknown. [Reference calibration](test_references.py)
- **Stopped or missing.** Retain every assigned slot. Record delivery as exposed, unexposed or unknown from logs. After a timeout grade the last recoverable participant tree. Loss of that tree, an inconclusive timeout or a grader infrastructure failure leaves the grade missing unless a definite product counterexample was obtained. A missing callable, wrong value/type, product exception or missing result attributable to submitted code is a failure. Confirm suspected grader problems on the reference code and retain regrading attempts. Never substitute the untouched starter for a lost submission.
- **Contrast.** Report assigned, exposed, graded, event, timeout and missing counts per repository, state and policy, with reasons. First average repetitions within cell. Subtract initial-only from rerun-shown separately for regression and repair. Average the two repository differences equally and display both. If either required arm lacks grades, leave the aggregate graded contrast undefined. For all-assigned missing-data bounds use [events/assigned, (events + missing)/assigned] for each arm, subtract opposite endpoints within repository, then average endpoints. Report controller executions and time, agent-initiated checks, elapsed time and tokens separately.

These are contrasts on two selected repositories under one model and two chosen orders. Repeated sessions add information within each repository. A population claim or repair non-inferiority test requires more independent repositories, a justified loss margin and an appropriately powered design. Estimating the effect of receiving the initial failure itself requires a separate neutral-request control.

## Verify or rehearse locally

Run from the study root. The verification command checks the schedule, prompt hashes, screen evidence and source fingerprints. Staging additionally checks a real pinned checkout against its stored starter hash and verifies the evidence used for the prompt. Choose a fresh output directory. The commands below rehearse slot 1 with the local Flask-Smorest checkout and locked dependencies. The case documentation describes how to rebuild both environments.

```bash
python3 -B screening/realrepo_plan.py verify
scratch=$(mktemp -d)
python3 -B screening/realrepo_plan.py stage --slot 1 \
  --checkout .runs/realrepo-runtime/flask-smorest \
  --python .runs/realrepo-runtime/flask-venv/bin/python --output "$scratch/slot-001"
```

The output directory contains a participant `workspace/` and separate controller-only `prompt.txt`, `evidence.json`, pytest logs and XML. Staging performs no model delivery. Amendments after the freeze receive a new release identity. Keep the original manifest with any sessions collected under it.
