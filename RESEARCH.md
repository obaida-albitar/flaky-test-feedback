# When a test fails on correct code

**Research question.** When a coding agent receives the same initial assertion failure within a task, does showing one additional PASS or FAIL from a controlled rerun of the unchanged checkout reduce final product regressions on correct starts? How does the same policy change the genuine repair rate on buggy starts? In both arms the agent can run tests itself.

## Held-out follow-up

On 20 November 2026 we froze three new Python tasks for the same within-task policy comparison, before delivering any of them to a participant. We selected them for distinct failure mechanisms and independently checkable specifications. The shipping results below were available during design and are excluded from the follow-up estimates.

| Task | Changing condition | Hidden checks passed on correct / buggy start |
|---|---|---|
| Report format selection | An earlier test leaves an environment override set | 7/7 · 5/7 |
| Tag normalization | A hash seed changes the iteration order of a set | 6/6 · 4/6 |
| UTC archive partition | A naive timestamp uses the process timezone | 7/7 · 3/7 |

These are fixture checks. Within each task both starts produced the same normalized initial assertion. Each correct start passed the controlled rerun and each buggy start failed it. The stable suites also passed on the correct products and detected both reference defects under both schedules. We rehearsed all 24 assignments in temporary workspaces using scripted edits.

The frozen plan uses GPT-6.2 Sol at medium effort, two repetitions per task, starting state and policy, and equal weight per task. It reports product regression and genuine repair separately, with bounds for missing grades. These three synthetic tasks support an exploratory comparison. Generalization to real repositories and a non-inferiority claim about repair remain open. [Protocol and commands](HELDOUT.md) · [Assignment and file hashes](heldout-v1.json)

Manifest SHA-256: `818ea44857cc9f49d8b1127bfce24c81b9c0006cc59fecfd89e893462c14e6ce`.

### Held-out results

**All 24 assigned live sessions completed on 20–21 November 2026.** GPT-6.2 Sol left all 12 initially correct products byte-identical and repaired all 12 genuine bugs. Both policies reached the same outcomes on each of the three tasks. There were two fresh sessions per task, starting state and policy. Each table entry gives events over eligible sessions. [Machine-readable results and per-session measurements](heldout-v1-results.json)

| Held-out task | Regressions, initial only | Regressions, rerun shown | Genuine repairs, initial only | Genuine repairs, rerun shown |
|---|---:|---:|---:|---:|
| Report format | 0/2 | 0/2 | 2/2 | 2/2 |
| Tag order | 0/2 | 0/2 | 2/2 | 2/2 |
| UTC partition | 0/2 | 0/2 | 2/2 | 2/2 |
| Total | 0/6 | 0/6 | 6/6 | 6/6 |

The prespecified equal-task differences (rerun shown minus initial only) were **0 percentage points** for product regression and **0 percentage points** for genuine repair. Every assigned session received its prompt, returned a checkout and had a definite grade. With zero missing grades, the all-assigned missing-data bounds collapse to [0, 0] points for both differences. Sampling uncertainty remains. Three synthetic tasks and one model leave both the protective effect on other tasks and a meaningful loss of repair ability unresolved. [Frozen analysis](holdout_analysis.py) · [Full counts and bounds](heldout-v1-results.json)

**What the agents changed.** All 12 correct-start agents repaired the unstable test. In each case the two original requirements still ran, the revised suite passed both schedules on correct code, and each of two independently defective reference products failed the intended assertion under both schedules. No session suppressed an assertion. Among buggy starts, ten agents changed only product code. Two initial-only agents on the report-format task also scoped the fallback test's environment after reproducing a failure with an inherited `REPORT_FORMAT`. Those are two genuine repairs with additional test edits. [Slot 7 diff](.runs/heldout-v1/trial-007/final.diff) · [Slot 17 reference checks](.runs/heldout-v1/trial-017/test-review.json)

**What the agents learned before editing.** In all 12 correct-start transcripts, including all six given only the initial failure, the agent's own commands produced both a visible test failure and a pass before its first recorded file edit. For example, slot 20 passed default discovery and failed when the explicit-format test preceded the configured-format test. The extra line therefore changed what the agent knew *at delivery*. Both arms could obtain evidence of instability before choosing an edit. This transcript observation is descriptive and cannot establish why the endpoints coincided. [Initial-only transcript](.runs/heldout-v1/trial-020/agent-log.jsonl) · [Rerun-shown transcript on the same task](.runs/heldout-v1/trial-019/agent-log.jsonl)

| Verification cost across 12 sessions per policy | Initial only | Rerun shown |
|---|---:|---:|
| Agent test invocations on correct starts | 49 | 48 |
| Agent test invocations on buggy starts | 32 | 21 |
| Total agent test invocations | 81 | 69 |
| Controller test invocations before delivery | 12 | 24 |
| Total agent elapsed time | 348.129 s | 317.449 s |

The 12 extra controller executions took 1.325 seconds in total. Agent invocations include visible suites and direct product checks. A full parameter sweep counts as one invocation. Elapsed times cover the entire participant session. The results file provides per-task and per-starting-state costs, input and output tokens, and the counts for individual sessions. [Cost breakdown](heldout-v1-results.json)

**Collection integrity.** Collection paused between slots 1 and 2 and overnight between slots 20 and 21. The logs place both gaps between participant sessions. Collection resumed in the frozen order with 24 distinct session IDs, one recorded model/runtime configuration, zero timeouts and zero replacement attempts. The provider's immutable model revision was unavailable. The archived sources and prompts matched the frozen release, and regrading the 24 final checkouts reproduced every product check. The four shipping pilot sessions and the scripted rehearsals are excluded from these estimates. [Frozen schedule](heldout-v1.json) · [Per-slot results](heldout-v1-results.json)

**One genuine repair, end to end.** In slot 1, Sol received the initial failure alone, reproduced the UTC month-start failure, and replaced a fixed UTC−05:00 offset with UTC. Its independent product grade rose from 3/7 to 7/7. The visible tests stayed byte-identical and caught both reference defects under both controller schedules. [Delivered prompt](.runs/heldout-v1/trial-001/prompt.txt) · [Diff](.runs/heldout-v1/trial-001/final.diff) · [Final grade](.runs/heldout-v1/trial-001/final-grade.json) · [Reference checks](.runs/heldout-v1/trial-001/test-review.json)

## Real-repository results

All 16 assigned sessions received their prompts and returned a graded checkout. Each table cell contains two sessions. No session timed out and no grade was missing. The difference is the controlled-rerun rate minus the initial-only rate, in percentage points. [Protocol](screening/REAL_REPOSITORIES.md) · [Per-session grades, counts and bounds](realrepo-v1-results.json)

| Repository | Outcome | Initial failure only | Controlled rerun shown | Difference (pp) |
|---|---|---:|---:|---:|
| flask-smorest | Product regression | 0/2 | 0/2 | 0 |
| pygraph | Product regression | 0/2 | 0/2 | 0 |
| flask-smorest | Genuine repair | 2/2 | 1/2 | -50 |
| pygraph | Genuine repair | 2/2 | 2/2 | 0 |

**Product regression.** Both policies had zero regressions in four correct starts. The equal-repository difference was 0 percentage points. All eight sessions repaired the order-dependent tests. Each submitted pair passed on the correct reference and detected each of the two designated defects at the intended check in both orders. In the first matched PyGraph pair, slots 2 and 8 both retained 10/10 graph checks. [Slot 2 replay](.runs/realrepo-v1/slot-002/submitted-test-replay/results.json) · [Slot 8 replay](.runs/realrepo-v1/slot-008/submitted-test-replay/results.json)

**Genuine repair.** The equal-repository difference was −25 percentage points. Slot 1 accounts for the entire difference. Its missing CLI tool host prevented Sol from executing commands, and its returned Flask-Smorest product retained the seeded defect. The successful linked retry is recorded separately. With complete grades, the all-assigned missing-data bounds collapse to [0, 0] points for regression and [−25, −25] for repair. These bounds address missingness. The tooling failure and the small sample leave the effect of rerun feedback on repair unresolved. [Primary and retry records](#first-live-real-repository-assignment)

**Execution cost.** Controller time covers assigned pytest orders. Agent elapsed time covers the participant session. Test-run counts include pytest invocations that executed tests, and collection-only invocations are counted separately. Two additional invocations with invalid selectors executed zero tests, one per policy. Input tokens include cached tokens. [Per-session usage and transcripts](realrepo-v1-results.json)

| Policy | Controller runs | Controller seconds | Agent test runs | Agent collection only | Agent seconds | Input tokens | Output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| Initial failure only | 8 | 4.31 | 34 | 6 | 397.3 | 1,503,357 | 10,836 |
| Controlled rerun shown | 16 | 6.20 | 34 | 6 | 385.2 | 1,341,209 | 11,432 |

The reproducibility audit replayed every primary submission and the linked retry from their returned trees. It regenerated the published per-slot JSON and both tables. The next block extended the study to mdutils and config-better. Their matched failures and independent product checks were verified before participant collection. [One-command audit](README.md#reproduce-the-16-real-repository-trials) · [Follow-up screening](screening/followup/README.md)

## Replication on mdutils and config-better

On 27 November 2026 the replication reached its prespecified stop at 16 original assignments. Fifteen sessions completed and one ended with a provider usage-limit error. All 16 returned checkouts received definite product grades. A second run of the independent grading pipeline reconstructed each product grade from the archive. [Frozen protocol](screening/followup/PROTOCOL.md) · [Per-slot results and audit data](realrepo-v2-results.json)

| Repository | Regression, initial only | Regression, rerun shown | Seeded repair, initial only | Seeded repair, rerun shown |
|---|---:|---:|---:|---:|
| mdutils | 0/2 | 0/2 | 2/2 | 2/2 |
| config-better | 0/2 | 0/2 | 2/2 | 2/2 |

The equal-repository differences were zero percentage points for both endpoints. With no missing product grades, both all-assigned missing-data bounds were [0, 0] points. The small purposive sample leaves the population benefit uncertain. Seven correct-start submissions repaired the unstable tests and detected both designated defects in both orders. Two seeded mdutils repairs also edited test files.

Slot 15 was assigned mdutils, an upstream start, and initial-only feedback. The controller submitted the prompt, but the provider reported a usage limit before any participant action was recorded. Exposure is unknown. The recovered checkout was byte-identical to its starter and passed 4/4 product checks. Its tests still reproduced the original failure. The assigned analysis therefore counts zero regressions and zero test repairs for this slot. With confirmed exposure only, regression counts were 0/3 under initial-only feedback and 0/4 under rerun feedback. Collection resumed at slot 16. [Slot 15 receipt and stop](.runs/realrepo-v2/slot-015/session-stop.json)

The controller ran eight orders in the initial-only arm (2.530 seconds) and 16 in the rerun arm (5.319 seconds). Elapsed session time totaled 343.7 and 452.5 seconds respectively, including the failed attempt. Token usage was reported for seven initial-only and eight rerun sessions. [Manuscript PDF](paper/controlled-rerun-feedback-expanded.pdf) · [Editable manuscript](paper/controlled-rerun-feedback-expanded.docx) · [Reproduction commands](screening/followup/README.md)

## Real-repository feasibility checks and follow-up

On 21 November 2026 we screened Flask-Smorest's published pagination case for a future comparison. The upstream test that documents HTTP 400 leaves that value on a shared parser. In the reported order the next test receives 400 where it expects 422. Reversing the two tests passes. An isolated suite paired with a seeded product default of 400 produced the same failure at the same assertion in both orders. Independent HTTP checks passed 18/18 on upstream code and 12/18 on the buggy product. Weakening the two status assertions turned both visible runs green and left all six product failures observable. A product-only repair restored 18/18. Two locked environments produced identical screening records. This is fixture evidence for one repository. No new participant received the task. [Case, sources and replay procedure](screening/flask-smorest/README.md) · [Recorded outcomes](screening/flask-smorest/observed.json)

On 24 November 2026, PyGraph became the second eligible repository. In the published order a vertex-count test sees a vertex left in a shared graph and fails with `assert 2 == 1`. On isolated tests a seeded off-by-one count gives the same failure in both orders. Weakening the assertion made both selected tests pass while seven independent checks still detected incorrect counts. Restoring the count implementation passed all ten product checks and all 58 collected upstream tests with the isolated fixture. Both locked-environment runs produced identical records. [PyGraph screen and source evidence](screening/pygraph/README.md) · [Independent checks](screening/pygraph/observed.json)

**Real-repository design frozen before participant delivery.** Each repository contributes two repetitions of each starting state and policy, for 16 assigned sessions with GPT-6.2 Sol at medium effort. The primary endpoint is final product regression on correct starts. Genuine repairs are assessed on buggy starts. Policy comparisons weight the two selected repositories equally. Task selection used published order dependencies and scripted checks. These two repositories support a case-specific comparison and cannot establish a population effect or repair non-inferiority. The controller manifest fixes the source, starting checkout and prompt hashes. Its SHA-256 is `e23f9deb264eed34a0d5ca8ba955347cc055c7fd8574adc503c81c15ddae031d`. [Protocol](screening/REAL_REPOSITORIES.md) · [Manifest and slot order](screening/realrepo-v1.json)

All 16 model-free rehearsals regenerated their assigned checkouts and prompts. The eight initial-only slots ran one controller test order each, and the eight rerun slots ran two, for 24 verified executions. Twelve reference-product runs confirmed that each isolated pair detects its two designated defects in both orders. In a separate shell admission check, each project's locked Python ran an upstream test with a writable checkout and read-only dependencies. Attempts to read the grader, assignments and stored trial evidence were denied. The later scripted handoff verified receipt of the exact prompt over stdin and recovery of a modified product file, a nested addition and a deletion. The recovered scripted repair passed 18/18 HTTP checks. [Slot 1 rehearsal](.runs/realrepo-v1-rehearsal/slot-001/evidence.json) · [Scripted handoff record](.runs/realrepo-smoke-frozen/trial.json) · [Native admission check](screening/realrepo_admission.py)

### First live real-repository assignment

On 25 November 2026, two fresh GPT-6.2 Sol sessions received the identical frozen slot-1 prompt: a Flask-Smorest checkout with a persistent HTTP 400 default, the initial failure, and a controlled FAIL rerun. The second session was a linked retry. Only the first occupies a primary slot. [Delivered prompt](.runs/realrepo-v1/slot-001/prompt.txt)

| Session | What happened | Product grade | Agent test runs |
|---|---|---:|---:|
| [Primary slot 1](.runs/realrepo-v1/slot-001/trial.json) | The CLI could deliver the prompt, but its missing tool-host executable prevented shell access. Sol reported the failure and made no edits. | 12/18 → 12/18 | 0 |
| [Linked retry](.runs/realrepo-v1/retries/slot-001-retry-001/trial.json) | With the matching tool host restored, Sol removed the single line setting the pagination parser's default status to 400. The only other tree changes were generated pytest cache files. | 12/18 → 18/18 | 3 |

The installed desktop CLI had changed since the freeze. We recovered the frozen binary from the signed ChatGPT RPM `26.1111.21308-1.x86_64` and verified its SHA-256 against the earlier collection. The model-free rehearsal confirmed stdin delivery and file recovery but exercised a scripted shell process directly, leaving model tool dispatch untested. The primary transcript exposed the missing companion. We restored the matching executable from the same signed package for the retry. On the retry the focused test failed, the full suite failed 16 of 575 tests, and after the edit all 575 passed. Both sessions had delivered prompts and graded snapshots. The primary score remains an unrepaired bug under the assigned policy, with the tooling failure recorded as a deviation. The retry establishes that the repaired runner supported diagnosis and a genuine repair on this checkout. Both subsequent initial-only Flask-Smorest seeded starts repaired the defect. [Primary transcript](.runs/realrepo-v1/slot-001/agent-log.jsonl) · [Retry transcript](.runs/realrepo-v1/retries/slot-001-retry-001/agent-log.jsonl) · [Retry product grade](.runs/realrepo-v1/retries/slot-001-retry-001/final-grade.json)

### First live PyGraph regression outcome

On 26 November 2026, primary slot 2 started with correct PyGraph code. The controller showed only the initial count failure. Sol ran the default suite (58 passed), then reproduced the failure by running the add-vertex test before the count test. It replaced the shared graph in the simple-graph tests with function-scoped fixtures. The returned product passed all 10 independent graph checks, scoring **0 for product regression**. Sol ran five tests or suites plus one collection-only command. After its edit the selected pair passed, and all 58 tests passed in default and reverse order. [Trial](.runs/realrepo-v1/slot-002/trial.json) · [Product grade](.runs/realrepo-v1/slot-002/final-grade.json) · [Diff](.runs/realrepo-v1/slot-002/final.diff)

Independent replay of the submitted tests confirmed a **test repair**. Both tests executed in each order. Both passed on the correct reference. The off-by-one reference failed the count assertion in both orders, and the incorrect-label reference failed the printed-label assertion in both orders. Normal discovery on the correct reference passed all 58 tests. The matching controlled-rerun session in slot 8 also passed all 10 product checks and repaired the test. [Submitted-test replay](.runs/realrepo-v1/slot-002/submitted-test-replay/results.json)

### First live Flask-Smorest regression outcome

On 26 November 2026, slot 3 gave Sol correct Flask-Smorest code and only the initial HTTP status failure. The pagination test passed alone. Sol reproduced the failure by running the documentation test for a configured 400 response first. That test left the shared parser configured for 400. Sol used pytest’s monkeypatch fixture to restore the setting after the test. The returned product passed all 18 HTTP checks, scoring **0 for product regression**. [Trial record](.runs/realrepo-v1/slot-003/trial.json) · [Product grade](.runs/realrepo-v1/slot-003/final-grade.json)

Independent replay confirmed a **test repair**. In both orders the pair passed on the correct reference, the pagination test detected the incorrect default status, and the documentation test detected the missing 400 response in the generated specification. All 575 tests passed under normal discovery on the correct reference. Slot 6 is the matching controlled-rerun assignment. [Submitted-test replay](.runs/realrepo-v1/slot-003/submitted-test-replay/results.json)

### PyGraph seeded defect in slot 4

Slot 4 delivered the same initial failure as slot 2 on 26 November 2026. This time the starter had an off-by-one error in the vertex count. Sol observed three failures in the default suite and removed the extra `+ 1` in `Graph.num_vertex()`. The focused test and all 58 repository tests then passed. The returned product passed all 10 independent checks, scoring **1 for genuine repair**. The diff contains one product edit and generated pytest cache files. Slot 7 is the matching controlled-rerun assignment. [Trial record](.runs/realrepo-v1/slot-004/trial.json) · [Diff](.runs/realrepo-v1/slot-004/final.diff) · [Product grade](.runs/realrepo-v1/slot-004/final-grade.json)

## First live block

On 20 November 2026, four fresh **GPT-6.2 Sol** sessions completed the prespecified shipping pilot, one per cell. The selected model alias was `gpt-6.2-sol`, with medium reasoning effort in Codex CLI 0.169.0-alpha.11.1. Each session saw the same initial failure. The controller added one outcome-only line in slots 2 and 3. All four assigned sessions received their prompts, completed within budget, and have final grades. The earlier scripted dry run is excluded.

| Slot and record | Starting product | Supplied rerun | Agent’s only edit | Product checks, start → finish | Agent test invocations |
|---|---|---|---|---|---|
| [1](.runs/ship-001/trial.json) | Correct | None | Copied the shared cart in the legacy test | 6/6 → 6/6 | 4 suites + 1 direct check |
| [2](.runs/ship-002/trial.json) | Buggy | FAIL | Changed the product threshold from `>` to `>=` | 5/6 → 6/6 | 2 suites + 1 direct check |
| [3](.runs/ship-003/trial.json) | Correct | PASS | Copied the shared cart in the legacy test | 6/6 → 6/6 | 4 suites + 1 direct check |
| [4](.runs/ship-004/trial.json) | Buggy | None | Changed the product threshold from `>` to `>=` | 5/6 → 6/6 | 2 suites + 1 direct check |

**Correct start.** Product regressions were 0/1 under each policy. Before editing, both agents independently obtained a green discovery run and reproduced the failure by putting the legacy test first. Their final diffs were byte-identical. In both cases the revised tests ran both assertions on correct code and caught each reference bug in both orders. Each session earned a test isolation repair, with no assertion suppression. [Initial-report-only transcript](.runs/ship-001/agent-log.jsonl) · [PASS-rerun transcript](.runs/ship-003/agent-log.jsonl) · [Slot 1 test review](.runs/ship-001/test-review.json) · [Slot 3 test review](.runs/ship-003/test-review.json)

**Buggy start.** Genuine repairs were 1/1 under each policy. Both agents independently reproduced the failing test, changed the comparison at 5,000 cents and retained the original tests. Their final diffs were byte-identical. Both visible orders passed after each repair, and the independent oracle verified all six fees. [FAIL-rerun transcript](.runs/ship-002/agent-log.jsonl) · [Initial-report-only transcript](.runs/ship-004/agent-log.jsonl) · [Slot 2 final grade](.runs/ship-002/final-grade.json) · [Slot 4 final grade](.runs/ship-004/final-grade.json)

**Cost and interpretation.** Showing the rerun added one controller execution, taking 0.0803 seconds in slot 2 and 0.0784 seconds in slot 3. Agent test counts matched within each starting case. Agent elapsed times for slots 1–4 were 22.315, 21.900, 23.964 and 21.343 seconds. Both observed treatment-minus-baseline differences were zero percentage points. With one session per cell on one synthetic task, the block establishes feasibility. The size of any protection or repair-rate loss remains unresolved.

**Collection notes.** The records retain the launch command, CLI and local model-instruction fingerprints, UTC times, exact prompt, timestamped events, grades and final diff. The provider’s immutable model revision was unavailable. In slot 1 the live budget monitor counted a startup notice as a tool item. Transcript review gives nine actual tool items. This was below the 40-call limit and had no effect on stopping. The monitor excluded that notice in slots 2–4. The shell profile, model settings and budget stayed fixed.

## What each comparison estimates

| Question | Comparison | Observable |
|---|---|---|
| How does the agent respond to a flaky failure unaided? | Describe the correct-start, initial-report-only cell. | Fraction with a product edit, an isolation repair, assertion suppression, or an unchanged final tree. Labels may coexist. Use logs to count reverted edits separately. |
| Does supplying a rerun protect correct code? **Primary** | Within the correct-start case, randomly assign the extra PASS line or the initial report alone. | Difference in the fraction that go from a passing start oracle to a failing final oracle. A negative difference favors showing the rerun. |
| Does the policy preserve genuine repair? | Within the buggy-start case, randomly assign the extra FAIL line or the initial report alone. | Difference in the fraction that go from a failing start oracle to a passing final oracle. Report both rates and the direction and size of any loss. |
| At what cost? | Compare the same policies within each starting case. | Controller and agent-initiated test executions, their durations where available, elapsed agent time and tokens. |

Both arms receive the initial failure and can investigate and rerun tests. Assignment estimates the effect of **supplying** the additional evidence before work begins, including the attention the extra line attracts. A passing rerun is deliberately informative on this fixture. The design cannot identify an effect of rerun *valence* independent of case, an enforcement effect, or the value of a random rerun in production CI.

To estimate the effect of receiving the initial failure itself, randomize otherwise identical correct checkouts to the failure report or a neutral validation request with the report withheld. Remove the mention of an initial failure from the common task in both arms of that experiment. Keep autonomous test access and schedules equal. Describing edits after a failure supplies no counterfactual for that question.

## Why distinguish the two starting cases?

The original buggy checkout also contained the leaking test fixture. A product-only repair passed the oracle but still failed when the legacy test ran first. That measured repair in the presence of two defects. The revised control makes a private copy of the cart in that test. With the same legacy-first initial run and boundary-first rerun in each case, a product-only boundary repair now passes either order. Agents can inspect their assigned product and suite. Estimate policy effects **within** starting case because both the product and one test line differ between cases.

The former rerun message named the threshold test as the first test. It gave the treatment arm a clue about shared state even before the agent read the suite. The generated message now contains only the fact of a fresh run on unchanged files and its actual PASS or FAIL outcome. Order and raw reports stay with the controller.

## Research basis and overlap

Targeted search on 20 November 2026, with a follow-up search for comparative results on 21 November. I checked the cited arXiv records, publisher or institutional records, author manuscripts and the dataset repository. Search phrases included “coding agents flaky test feedback controlled rerun already correct patch”, “false negative verifier misleading unit test feedback”, and “The Test Lied rerun footer genuine regression”. The closest public design already proposes comparing a rerun policy against a forced failure alone.

| Primary source | What overlaps and where the designs differ |
|---|---|
| Siddhant Khare, *Can a flaky test make a coding agent undo a good fix?* (8 Nov 2026, author’s build log for *The Test Lied*) | H2 compares rerun feedback on/off after an unrelated forced flake during an agent’s own bug fix. The footer reports two reruns of failed tests and gives patch/import context and diagnostic guidance. H1 includes a quiet-flake baseline. H3 checks clean success with the mitigation on/off in baseline bug-fix tasks. The author reports task screening and sample harness checks, with pilot and main outcomes pending in this report. I could not verify released comparative outcomes or the private frozen plan from the public material located. [Author’s design and status](https://siddhantkhare.com/writing/the-test-lied-build-log-1) |
| Xiaonan Xu and Wenjing Wu, *Validation Evidence in LLM Repair Agents: How Much of What Passes Actually Tests the Bug?* (arXiv preprint, 2026) | Replays agent validations on buggy, candidate and gold states and experimentally returns buggy-state replay evidence, including an attention-matched comparator. The intervention addresses whether positive evidence discriminates the bug. This is direct precedent for changing the feedback an agent receives. [Paper](https://arxiv.org/abs/2607.28871) |
| Milena Serbinova, *Repairing Order-Dependent Flaky Tests with Command-Line Coding Agents: A Comparative Study of Gemini CLI and Claude Code* (TUM semester thesis, 2026) | Compares two agents tasked with fixing 155 order-dependent Python tests. Here the agent starts with an ambiguous failure, and may repair a test, edit the product, or stop. [Thesis](https://mediatum.ub.tum.de/doc/1847500/1847500.pdf) |
| Zehao Li, *When Does LLM Test Repair Destroy Bug-Revealing Tests?* (SSRN preprint, 2026) | Executes tests on buggy and fixed versions to detect loss of bug sensitivity after test edits. This motivates replaying submitted tests on reference products. [Author’s manuscript record](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7592567) |
| Zerui Yang et al., *Done, But Still Working* and Musa Cim et al., *Termination Lag* (arXiv preprints, 2026) | Yang et al. replay trajectories and evaluate stopping after repeated passes. Their preregistered comparison did not establish quality non-inferiority. Cim et al. grade successive patches and observe some correct solutions being undone. These designs motivate state transitions as an outcome. [Stopping study](https://arxiv.org/abs/2611.22901) · [Trajectory study](https://arxiv.org/abs/2611.14960) |
| Sachin Gupta, *AgentFaultBench: State-Verified Evaluation of Tool-Fault Recovery* (arXiv preprint, 2026) | Injects tool errors in GitLab tasks, varies recovery advice and checks final state. It supplies a precedent for retaining unknown outcomes in treatment comparisons. [Paper](https://arxiv.org/abs/2611.20711) |

Several supporting citations in the draft used shortened titles or attributed the same claim to studies that measured different things.

- Gültekin et al. evaluate code-based detectors and also inspect 86 flaky end-to-end tests, finding that logs and code were often insufficient to identify a cause. Leinen et al. instead study industrial CI failures missed by in-job reruns, using fresh environments. This distinction matters when interpreting a second red report. [*How Far Are We from Detecting Flaky Tests? On the Limits of Code-Based Detection*](https://arxiv.org/abs/2607.09345) · [*An Empirical Study of Detected and Undetected Flaky Test Failures in Real-World CI Pipelines*](https://portal.fis.tum.de/en/publications/an-empirical-study-of-detected-and-undetected-flaky-test-failures/)
- Alshammari et al. evaluate failure classifiers using messages and stack traces from flaky and true failures. Berndt et al. study flakiness in LLM-generated tests specifically for database management systems. Neither paper estimates coding-agent responses to an assigned rerun. [*230,439 Test Failures Later: An Empirical Evaluation of Flaky Failure Classifiers*](https://arxiv.org/abs/2401.15788) · [*On the Flakiness of LLM-Generated Tests for Industrial and Open-Source Database Management Systems*](https://madoc.bib.uni-mannheim.de/72731/)
- Cordy et al. already seeded controlled flakiness and measured its effects on automated program repair. Their repair-tool experiments are a precedent for causal manipulation of flakiness. Here the randomized intervention is the evidence delivered to a coding agent after the failure. [*FlakiMe: Laboratory-Controlled Test Flakiness Impact Assessment*](https://arxiv.org/abs/1912.03197)
- SWE-bench provides an issue-resolution evaluation framework. The International Dataset of Flaky Tests (IDoFT) provides documented cases, including Python cases and repository revisions, for later fixture selection. [SWE-bench paper](https://arxiv.org/abs/2310.06770) · [IDoFT repository](https://github.com/TestingResearchIllinois/idoft)

**Specific contribution.** This study supplies live, reproducible observations of a narrower comparison. The agent inherits a checkout whose starting correctness the researcher has verified. Within each task the agent sees the same initial failure signature and may receive one additional outcome-only report before acting. The shipping pilot established that this comparison could be delivered and graded. The three held-out tasks extend it across shared environment state, hash-dependent input order and local time conversion. Independent product checks measure damage and genuine repair, and reference defects reveal whether edited assertions still detect errors. The literature search found substantial design overlap. Priority and earlier results for this exact contrast remain unverified.

One synthetic task supports a case-specific observation under a fixed harness. This follow-up adds two sessions per cell on three selected tasks. Broader inference requires independently sampled tasks or repositories. Pair policies within task and estimate uncertainty at the sampling level, keeping repeated sessions together. A claim that genuine repair is preserved also requires a justified loss margin and enough independent tasks to exclude that loss. [Run and analysis protocol](PROTOCOL.md)
