"""Regrade the completed realrepo-v1 release and reproduce its published reports."""

import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from statistics import mean

import realrepo_plan as plan
from realrepo_grade import grade_trial
from realrepo_session import tree_hash
from realrepo_trial import MANIFEST_SHA256, ROOT, RUNTIME, SERIES, file_hash, load
from test_references import prepare_reference


def same(label, actual, expected):
    if actual != expected:
        raise ValueError(f"{label}: got {actual!r}, expected {expected!r}")


def transcript(trial, slot, stop):
    events = [json.loads(line)["event"] for line in (trial / "agent-log.jsonl").read_text().splitlines()]

    def single(kind):
        event, = [e for e in events if e["type"] == kind]
        return event

    same("delivered prompt", single("controller.submitted")["prompt_sha256"], slot["prompt_sha256"])
    same("stop status", single("controller.stop")["status"], stop["session_status"])
    same("participant usage", single("turn.completed")["usage"], stop["usage"])
    executed = collected = invalid = 0
    for event in events:
        item = event.get("item", {})
        if event["type"] != "item.completed" or item.get("type") != "command_execution":
            continue
        command = item["command"]
        if "python -m pytest" not in command:
            continue
        # The archived compound commands collect selectors before a single test
        # run. Slot 14's -qq collection lists modules, so its -q fallback runs.
        collected += command.count("--collect-only")
        output = item["aggregated_output"]
        if re.search(r"(?m)^=*[ \t]*\d+ (passed|failed)\b.* in [\d.]+s", output):
            executed += 1
        elif "--collect-only" not in command:
            if "ERROR: not found:" not in output:
                raise ValueError(f"Unclassified pytest invocation {item['id']}")
            invalid += 1
    return single("thread.started")["thread_id"], dict(agent_test_runs=executed,
                agent_invalid_selection_runs=invalid, agent_collection_only_runs=collected)


def replay_tests(trial, repo, cli, tmp):
    """Replay the complete submitted test side on each calibrated reference product."""
    case = plan.load_screen(repo)
    package, checkout, venv = (("py_graph_t", "PyGraph", "pygraph-venv") if repo == "pygraph"
                               else ("flask_smorest", "flask-smorest", "flask-venv"))
    archived = load(trial / "submitted-test-replay/results.json")
    for ref in ("correct", "primary", "secondary"):
        reference = tmp / ref
        prepare_reference(case, repo, RUNTIME / checkout, reference, ref)
        orders = {"discovery": (), **case.ORDERS} if ref == "correct" else case.ORDERS
        for order, selectors in orders.items():
            with tempfile.TemporaryDirectory(dir=tmp) as fresh:
                work = Path(fresh) / "work"
                shutil.copytree(trial / "returned", work, symlinks=True)
                shutil.rmtree(work / package)
                shutil.copytree(reference / package, work / package)
                rules = ('permissions.replay.filesystem={":minimal"="read",":workspace_roots"={"."="write"},' +
                         ",".join(json.dumps(str(p)) + '="read"' for p in
                                  (RUNTIME / "python", RUNTIME / venv, cli)) + "}")
                args = [cli, "sandbox", "-C", work, "-P", "replay", "-c", rules, "-c",
                        "permissions.replay.network.enabled=false", "--", "/usr/bin/env", "-i",
                        "PATH=/usr/bin:/bin", "HOME=" + str(work), "LC_ALL=C", "TZ=UTC",
                        "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1", "PYTHONHASHSEED=0", RUNTIME / venv / "bin/python",
                        "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short",
                        "--junitxml=audit.xml", *selectors]
                run = subprocess.run(args, cwd=work, capture_output=True, text=True, timeout=120)
                if not (work / "audit.xml").is_file():
                    raise ValueError(f"{ref}/{order} replay failed to produce XML: {run.stderr[-1000:]}")
                cases = ET.parse(work / "audit.xml").findall(".//testcase")
            if not cases or any(c.find("error") is not None or c.find("skipped") is not None for c in cases):
                raise ValueError(f"Incomplete {ref}/{order} replay")
            if selectors:
                same("test order", [c.get("name") for c in cases], [s.split("::")[-1] for s in selectors])
            failures = {c.get("name"): c.find("failure").get("message") for c in cases
                        if c.find("failure") is not None}
            expected_names = [] if ref == "correct" else [
                (case.VICTIM if ref == "primary" else case.POLLUTER).split("::")[-1]]
            same("defect detection", list(failures), expected_names)
            same("pytest exit code", run.returncode, int(ref != "correct"))
            report = dict(executed=len(cases), exit_code=run.returncode, failures=failures)
            # Pytest embeds graph instance addresses in assertion messages.
            def normalized(data):
                return re.sub(r" at 0x[0-9a-f]+>", " at <address>>", json.dumps(data, sort_keys=True))
            same(f"{ref}/{order}", normalized(report), normalized(archived[ref][order]))


def audit_trial(trial, slot, frozen, cli, retry=False):
    record = load(trial / "trial.json")
    stop = load(trial / "session-stop.json")
    evidence = load(trial / "evidence.json")
    repo, variant = slot["repo"], slot["variant"]
    for source in (record, evidence):
        same("assignment", source["assignment"], slot)
        same("manifest", source["manifest_sha256"], MANIFEST_SHA256)
    same("trial identity", [record["release"], record["model"], record["phase"], record.get("retry_of")],
         [frozen["release"], frozen["model"], "linked_retry" if retry else "live", "slot-001" if retry else None])
    same("completed capture", [record["terminal"], stop["scripted"], stop["exposed"], stop["prompt_submitted"],
                               stop["snapshot_recovered"], stop["session_status"]],
         [True, False, True, True, True, "completed"])
    for key in ("exposed", "session_status", "elapsed_seconds", "usage", "cli_sha256"):
        same(key, record[key], stop[key])
    same("prompt", file_hash(trial / "prompt.txt"), slot["prompt_sha256"])
    starter = frozen["starter_sha256"][repo][variant]
    same("starter", tree_hash(trial / "workspace"), starter)
    same("staging fingerprint", evidence["starter_sha256"], starter)
    for name, digest in record["controller_sha256"].items():
        same(name, file_hash(trial / "controller" / name), digest)
    same("grading source", file_hash(plan.HERE / "realrepo_grade.py"), record["controller_sha256"]["realrepo_grade.py"])
    thread, counts = transcript(trial, slot, stop)
    for key, value in counts.items():
        same(key, value, record.get(key, 0))
    runs = evidence["controller_runs"]
    same("controller orders", set(runs), {"initial", "rerun"} if slot["policy"] == "controlled_rerun" else {"initial"})
    same("controller count", len(runs), record["controller_test_runs"])
    case = plan.load_screen(repo)
    for order, run in runs.items():
        cases = ET.parse(trial / f"{order}.xml").findall(".//testcase")
        same("controller selectors", [c.get("name") for c in cases], [s.split("::")[-1] for s in case.ORDERS[order]])
        same("controller executions", len(cases), run["executed"])
        if any(c.find("error") is not None or c.find("skipped") is not None for c in cases):
            raise ValueError(f"Incomplete controller run {order}")
        failures = [c.get("name") for c in cases if c.find("failure") is not None]
        red = order == "initial" or variant == "isolated_bug"
        same("controller failures", failures, [case.VICTIM.split("::")[-1]] if red else [])
        same("controller status", run["status"], "fail" if red else "pass")
    with tempfile.TemporaryDirectory(prefix="realrepo-audit-") as scratch:
        tmp = Path(scratch)
        for name in ("workspace", "returned"):
            shutil.copytree(trial / name, tmp / name, symlinks=True)
        grade = grade_trial(tmp, repo, RUNTIME)
        if grade["status"] == "unknown":
            log = next((tmp / "grade-attempts/001").glob("control-*.stderr"), None)
            raise ValueError(f"Indeterminate grade: {grade['reasons']} {log.read_text() if log else ''}")
        same("per-check grade", grade, load(trial / "final-grade.json"))
        same("snapshot changes", load(tmp / "grade-attempts/001/changes.json"),
             load(trial / "grade-attempts/001/changes.json"))
        same("whole-tree diff", file_hash(tmp / "final.diff"), file_hash(trial / "final.diff"))
        if variant == "upstream":
            same("test replay record", record["submitted_test_replay"], "submitted-test-replay/results.json")
            replay_tests(trial, repo, cli, tmp)
        else:
            # Every reviewed seeded checkout changed only the product or pytest cache.
            source_edits = [p for p in grade["changed_paths"] if Path(p).parts[0] != ".pytest_cache"]
            if set(source_edits) - {str(case.PRODUCT)}:
                raise ValueError("Unexpected test-side edit on a seeded checkout")
    regression = grade["status"] == "fail" if variant == "upstream" else None
    repair = grade["status"] == "pass" if variant == "isolated_bug" else None
    test_repair = True if variant == "upstream" else None
    for key, value in dict(grade_status=grade["status"], product_regression=regression, genuine_repair=repair,
                           test_repair=test_repair, assertion_suppression=False).items():
        same(key, value, record[key])
    relative = trial.relative_to(ROOT)
    replay = relative / "submitted-test-replay/results.json" if test_repair else None
    row = dict(**slot, exposed=stop["exposed"], session_status=stop["session_status"], grade=grade["status"],
               passed=grade["passed"], total=grade["total"], product_regression=regression, genuine_repair=repair,
               test_repair=test_repair, assertion_suppression=record["assertion_suppression"],
               controller_test_runs=len(runs), controller_seconds=round(sum(r["elapsed_seconds"] for r in runs.values()), 4),
               **counts, elapsed_seconds=stop["elapsed_seconds"], usage=stop["usage"],
               deviations=record["deviations"], review_notes=record["review_notes"], trial=str(relative / "trial.json"),
               test_replay=str(replay) if replay else None, local_model_messages_sha256=stop["local_model_messages_sha256"])
    return row, thread


def summarize(slots):
    analysis = {}
    for event, variant in (("product_regression", "upstream"), ("genuine_repair", "isolated_bug")):
        repos = {}
        for repo in plan.TASKS:
            cells = {}
            for policy in plan.POLICIES:
                arm = [s for s in slots if (s["repo"], s["variant"], s["policy"]) == (repo, variant, policy)]
                n = len(arm)
                graded = sum(s[event] is not None for s in arm)
                events = sum(s[event] is True for s in arm)
                cells[policy] = dict(assigned=n, exposed=sum(s["exposed"] is True for s in arm),
                                     graded=graded, events=events, missing=n-graded,
                                     timeouts=sum(s["session_status"] == "timeout" for s in arm),
                                     rate=events/graded if graded else None,
                                     all_assigned_bounds=[events/n, (events+n-graded)/n])
            a, b = (cells[p] for p in plan.POLICIES)
            bounds = [b["all_assigned_bounds"][i] - a["all_assigned_bounds"][1-i] for i in (0, 1)]
            repos[repo] = dict(**cells, difference=b["rate"]-a["rate"] if None not in (a["rate"], b["rate"]) else None,
                               all_assigned_bounds=bounds)
        differences = [r["difference"] for r in repos.values()]
        analysis[event] = dict(repositories=repos, equal_weight_difference=mean(differences) if None not in differences else None,
                               all_assigned_bounds=[mean(r["all_assigned_bounds"][i] for r in repos.values()) for i in (0, 1)])
    costs = {}
    for policy in plan.POLICIES:
        arm = [s for s in slots if s["policy"] == policy]
        costs[policy] = {k: round(sum(s[k] for s in arm), 4) for k in (
            "controller_test_runs", "controller_seconds", "agent_test_runs", "agent_collection_only_runs",
            "agent_invalid_selection_runs", "elapsed_seconds")}
        costs[policy]["usage"] = {k: sum(s["usage"][k] for s in arm) for k in arm[0]["usage"]}
    return analysis, costs


def tables(analysis, costs):
    outcomes = ["| Repository | Outcome | Initial failure only | Controlled rerun shown | Difference (pp) |",
                "|---|---|---:|---:|---:|"]
    for event, result in analysis.items():
        for repo, cells in result["repositories"].items():
            rates = [f"{cells[p]['events']}/{cells[p]['graded']}" for p in plan.POLICIES]
            label = event.replace("_", " ").capitalize()
            outcomes.append(f"| {repo} | {label} | {' | '.join(rates)} | {100*cells['difference']:g} |")
    expenses = ["| Policy | Controller runs | Controller seconds | Agent test runs | Agent collection only | Agent seconds | Input tokens | Output tokens |",
                "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for policy, label in zip(plan.POLICIES, ("Initial failure only", "Controlled rerun shown")):
        c = costs[policy]
        expenses.append(f"| {label} | {c['controller_test_runs']} | {c['controller_seconds']:.2f} | {c['agent_test_runs']} | "
                        f"{c['agent_collection_only_runs']} | {c['elapsed_seconds']:.1f} | {c['usage']['input_tokens']:,} | "
                        f"{c['usage']['output_tokens']:,} |")
    return ["\n".join(t) for t in (outcomes, expenses)]


def audit():
    output = ROOT / ".runs/realrepo-v1-audit"
    frozen = plan.verify()
    same("release fingerprint", file_hash(plan.PLAN), MANIFEST_SHA256)
    cli = RUNTIME / "codex-pinned/bin/codex"
    same("CLI digest", file_hash(cli), load(SERIES / "slot-001/trial.json")["cli_sha256"])
    os.environ["REALREPO_CODEX_BIN"] = str(cli)
    paths = [SERIES / f"slot-{s['slot']:03d}" for s in frozen["slots"]]
    retry = SERIES / "retries/slot-001-retry-001"
    same("primary archive membership", set(SERIES.glob("slot-*")), set(paths))
    same("linked retries", set(retry.parent.iterdir()), {retry})
    rows, threads = [], set()
    for path, slot in zip([*paths, retry], [*frozen["slots"], frozen["slots"][0]]):
        try:
            row, thread = audit_trial(path, slot, frozen, cli, retry=path == retry)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            raise ValueError(f"{path.name}: {exc}") from exc
        if thread in threads:
            raise ValueError(f"Duplicate participant thread in {path}")
        threads.add(thread)
        print(f"{path.name}  {row['grade']}  {row['passed']}/{row['total']}", flush=True)
        if path == retry:
            retry_row = row
        else:
            rows.append(row)
    same("original slot 1 and separate retry repairs", [rows[0]["genuine_repair"], retry_row["genuine_repair"]],
         [False, True])
    analysis, cost = summarize(rows)
    report = dict(release=frozen["release"], manifest_sha256=MANIFEST_SHA256, model=frozen["model"],
                  analysis=analysis, cost=cost, slots=rows, excluded_linked_retry=retry_row["trial"])
    result = json.dumps(report, indent=2) + "\n"
    expected = (ROOT / "realrepo-v1-results.json").read_text()
    if result != expected:
        raise ValueError("Published JSON differs:\n" + "".join(difflib.unified_diff(
            expected.splitlines(True), result.splitlines(True), fromfile="published", tofile="regenerated")))
    summary = tables(analysis, cost)
    section = (ROOT / "RESEARCH.md").read_text().split("## Real-repository results\n", 1)[1].split("\n## ", 1)[0]
    same("published Markdown tables", re.findall(r"(?m)^\|[^\n]*(?:\n\|[^\n]*)*", section), summary)
    output.mkdir(exist_ok=True, parents=True)
    for name, content in (("realrepo-v1-results.json", result), ("summary.md", "\n\n".join(summary) + "\n"),
                          ("linked-retry.json", json.dumps(retry_row, indent=2) + "\n")):
        with tempfile.NamedTemporaryFile(mode="w", dir=output, delete=False) as dest:
            dest.write(content)
        Path(dest.name).replace(output / name)
    print(f"Verified {len(rows)} primary slots and one linked retry. Reproduced both published tables.\n{output}")


def packaged_audit():
    """Verify packaged Block 1 transcripts, diffs, and published summaries without regrading."""
    frozen = plan.verify()
    same("release fingerprint", file_hash(plan.PLAN), MANIFEST_SHA256)
    published = load(ROOT / "realrepo-v1-results.json")
    same("published release", published["release"], frozen["release"])
    same("published manifest", published["manifest_sha256"], MANIFEST_SHA256)
    same("published model", published["model"], frozen["model"])
    linked_retry_pub = load(ROOT / ".runs/realrepo-v1-audit/linked-retry.json")
    paths = [SERIES / f"slot-{s['slot']:03d}" for s in frozen["slots"]]
    retry = SERIES / "retries/slot-001-retry-001"
    same("primary archive membership", set(SERIES.glob("slot-*")), set(paths))
    same("linked retries", set(retry.parent.iterdir()), {retry})
    rows, threads = [], set()
    retry_row = None
    for idx, (path, slot) in enumerate(zip([*paths, retry], [*frozen["slots"], frozen["slots"][0]])):
        is_retry = path == retry
        for name in ("trial.json", "session-stop.json", "evidence.json", "agent-log.jsonl", "final.diff"):
            if not (path / name).is_file():
                raise ValueError(f"Missing packaged artifact {path / name}")
        record = load(path / "trial.json")
        stop = load(path / "session-stop.json")
        evidence = load(path / "evidence.json")
        for source in (record, evidence):
            same("assignment", source["assignment"], slot)
            same("manifest", source["manifest_sha256"], MANIFEST_SHA256)
        same("trial identity", [record["release"], record["model"], record["phase"], record.get("retry_of")],
             [frozen["release"], frozen["model"], "linked_retry" if is_retry else "live", "slot-001" if is_retry else None])
        same("completed capture", [record["terminal"], stop["scripted"], stop["exposed"], stop["prompt_submitted"],
                                   stop["snapshot_recovered"], stop["session_status"]],
             [True, False, True, True, True, "completed"])
        for key in ("exposed", "session_status", "elapsed_seconds", "usage", "cli_sha256"):
            same(key, record[key], stop[key])
        same("staging fingerprint", evidence["starter_sha256"], frozen["starter_sha256"][slot["repo"]][slot["variant"]])
        runs = evidence["controller_runs"]
        same("controller orders", set(runs), {"initial", "rerun"} if slot["policy"] == "controlled_rerun" else {"initial"})
        same("controller count", len(runs), record["controller_test_runs"])
        thread, counts = transcript(path, slot, stop)
        if thread in threads:
            raise ValueError(f"Duplicate participant thread in {path}")
        threads.add(thread)
        for key, value in counts.items():
            same(key, value, record.get(key, 0))
        diff_text = (path / "final.diff").read_text()
        if sum(counts.values()) == 0 and record["grade_status"] == "fail" and not record["test_repair"]:
            same("empty diff on unexecuted slot", diff_text, "")
        elif record["test_repair"] or record["genuine_repair"]:
            if not diff_text.strip():
                raise ValueError(f"Expected non-empty diff in {path / 'final.diff'}")
        pub_row = linked_retry_pub if is_retry else published["slots"][idx]
        relative = path.relative_to(ROOT)
        replay = relative / "submitted-test-replay/results.json" if record["test_repair"] else None
        expected_total = 18 if slot["repo"] == "flask-smorest" else 10
        same("total checks", pub_row["total"], expected_total)
        if record["grade_status"] == "pass":
            same("passed checks", pub_row["passed"], expected_total)
        elif not (0 <= pub_row["passed"] < expected_total):
            raise ValueError(f"Unexpected failing pass count in {path}: {pub_row['passed']}/{expected_total}")
        expected_row = dict(
            **slot,
            exposed=stop["exposed"],
            session_status=stop["session_status"],
            grade=record["grade_status"],
            passed=pub_row["passed"],
            total=pub_row["total"],
            product_regression=record["product_regression"],
            genuine_repair=record["genuine_repair"],
            test_repair=record["test_repair"],
            assertion_suppression=record["assertion_suppression"],
            controller_test_runs=len(runs),
            controller_seconds=round(sum(r["elapsed_seconds"] for r in runs.values()), 4),
            **counts,
            elapsed_seconds=stop["elapsed_seconds"],
            usage=stop["usage"],
            deviations=record["deviations"],
            review_notes=record["review_notes"],
            trial=str(relative / "trial.json"),
            test_replay=str(replay) if replay else None,
            local_model_messages_sha256=stop["local_model_messages_sha256"],
        )
        same(f"{path.name} published row", pub_row, expected_row)
        print(f"{path.name}  {pub_row['grade']}  {pub_row['passed']}/{pub_row['total']}", flush=True)
        if is_retry:
            retry_row = pub_row
        else:
            rows.append(pub_row)
    same("original slot 1 and separate retry repairs", [rows[0]["genuine_repair"], retry_row["genuine_repair"]],
         [False, True])
    same("excluded linked retry pointer", published["excluded_linked_retry"], retry_row["trial"])
    analysis, cost = summarize(rows)
    same("published analysis", analysis, published["analysis"])
    same("published cost", cost, published["cost"])
    summary = tables(analysis, cost)
    print()
    print("\n\n".join(summary))
    print(f"\nVerified {len(rows)} primary slots and one linked retry in packaged mode. Reproduced both published tables.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packaged", action="store_true",
                        help="Verify packaged transcripts, diffs, and published summaries without .runs/realrepo-runtime")
    args = parser.parse_args()
    try:
        has_runtime = (RUNTIME / "codex-pinned/bin/codex").is_file() and (ROOT / "RESEARCH.md").is_file()
        if args.packaged or not has_runtime:
            packaged_audit()
        else:
            audit()
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Audit failed: {exc}\n")
