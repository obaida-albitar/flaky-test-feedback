"""Independently regrade all frozen primaries and replay submitted test requirements."""
import argparse
import json
import os
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from statistics import mean

from release import (BIN, CASES, HERE, PLAN, POLICIES, PYTHON, ROOT, SERIES, checkout, file_hash,
                     load, save, tree_hash, verify)
from grade import grade, sandbox
from realrepo_grade import save_difference
from holdout_analysis import arm_counts, difference


def require(condition, message):
    if not condition:
        raise ValueError(message)


def test_replay(trial, repo, logs):
    package = "mdutils" if repo=="mdutils" else "configbetter"
    _, polluter, victim = CASES[repo]
    reports = {}
    signatures = load(HERE/"observed.json")["cases"][repo]["stages"]
    for ref in ("isolated","seeded","secondary"):
        orders = {"initial":[polluter,victim],"rerun":[victim,polluter]}
        if ref=="isolated":
            orders["discovery"] = []
        for order,selectors in orders.items():
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                work = root/"work"
                checkout(repo,ref,root/"reference")
                shutil.copytree(trial/"returned",work,symlinks=True)
                shutil.rmtree(work/package)
                shutil.copytree(root/"reference"/package,work/package)
                scratch = work/".audit-temp"
                scratch.mkdir()
                env = dict(PATH=os.defpath,HOME=str(scratch),TMPDIR=str(scratch),LANG="C.UTF-8",TZ="UTC",
                           PYTHONHASHSEED="0",PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",PYTHONDONTWRITEBYTECODE="1")
                result = sandbox(BIN/"codex",work,[],[PYTHON,"-B","-m","pytest","-q","-p","no:cacheprovider",
                                                      "--tb=short","--junitxml=.audit-temp/tests.xml",*selectors],env)
                log = logs/f"{ref}-{order}"
                log.with_suffix(".txt").write_text(result.stdout+result.stderr)
                xml = scratch/"tests.xml"
                require(xml.is_file(),f"No replay XML at {log}")
                shutil.copyfile(xml,log.with_suffix(".xml"))
                cases = ET.parse(xml).findall(".//testcase")
                failures = {}
                for c in cases:
                    f = c.find("failure")
                    if f is not None:
                        match = re.search(r"^E\s+([^\n]+)",f.text or "",re.MULTILINE)
                        msg = match[1] if match else f.get("message","")
                        paths = {}
                        def normalize(m):
                            return paths.setdefault(m[0],f"<temp-{len(paths)+1}>")
                        msg = re.sub(re.escape(str(scratch))+r"/tmp[\w-]+",normalize,msg)
                        failures[c.get("name")] = msg
                names = [c.get("name") for c in cases]
                expected = signatures[ref]["orders"][order]
                required = {f["selector"].split("::")[-1]:f["message"] for f in expected["failures"]}
                # Additional tests in discovery are legitimate. The two required
                # behaviors must still execute, and mutants must fail as calibrated.
                complete = (all(c.find("error") is None and c.find("skipped") is None for c in cases) and
                            (names==[s.split("::")[-1] for s in selectors] if selectors else
                             {p.split("::")[-1] for p in (victim,polluter)} <= set(names)))
                comparable = dict(failures)
                if repo == "mdutils" and ref == "seeded":
                    # A submitted test can use an explicit temporary directory.
                    # Retain the exception, filename and failing test identity.
                    name = victim.split("::")[-1]
                    if name in comparable:
                        comparable[name] = re.sub(r"'<temp-\d+>/Test_file\.md'", "'Test_file.md'", comparable[name])
                reports[f"{ref}-{order}"] = dict(executed=len(cases),exit_code=result.returncode,failures=failures,
                    matched=complete and comparable==required and result.returncode==int(bool(required)))
    return reports


def analyze(rows):
    results = {}
    for event,variant in (("regression","upstream"),("repair","seeded")):
        repos = {}
        for repo in CASES:
            arms = {p:arm_counts([r for r in rows if (r["repo"],r["variant"],r["policy"])==(repo,variant,p)],event)
                    for p in POLICIES}
            repos[repo] = {**arms,**difference(*(arms[p] for p in POLICIES))}
        diffs = [r["graded_difference"] for r in repos.values()]
        results[event] = dict(repositories=repos,equal_repository_difference=None if None in diffs else mean(diffs),
            all_assigned_bounds=[mean(r["all_assigned_bounds"][i] for r in repos.values()) for i in (0,1)])
    return results


def audit(logs):
    plan = verify()
    dirs = [SERIES/f"slot-{s['slot']:03}" for s in plan["slots"]]
    require(set(SERIES.glob("slot-*"))==set(dirs),"Incomplete or unexpected primary slot directories")
    rows, threads = [], set()
    for slot,trial in zip(plan["slots"],dirs):
        assignment, evidence, stop = (load(trial/n) for n in ("assignment.json","evidence.json","session-stop.json"))
        repo, variant = slot["repo"],slot["variant"]
        require(assignment["phase"]=="primary" and assignment["slot"]==slot and
                assignment["manifest_sha256"]==evidence["manifest_sha256"]==file_hash(PLAN),"Assignment drift")
        require(file_hash(trial/"prompt.txt")==slot["prompt_sha256"] and
                tree_hash(trial/"workspace")==plan["starter_sha256"][repo][variant],"Starter or prompt drift")
        runs = evidence["controller_runs"]
        expected_orders = {"initial","rerun"} if slot["policy"]=="controlled_rerun" else {"initial"}
        require(set(runs)==expected_orders,"Wrong controller orders")
        known = load(HERE/"observed.json")["cases"][repo]["stages"][variant]["orders"]
        for name,run in runs.items():
            require({k:run[k] for k in ("executed","failures")}==known[name],"Controller evidence drift")
            pair = list(CASES[repo][1:])
            if name == "rerun":
                pair.reverse()
            cases = ET.parse(trial/f"{name}.xml").findall(".//testcase")
            require([c.get("name") for c in cases]==[s.split("::")[-1] for s in pair]
                    and len(cases)==run["executed"],"Controller JUnit order mismatch")
            require(all(c.find("error") is None and c.find("skipped") is None for c in cases)
                    and [s for s,c in zip(pair,cases) if c.find("failure") is not None]
                    == [f["selector"] for f in run["failures"]],"Controller JUnit outcome mismatch")
        events = [json.loads(line)["event"] for line in (trial/"agent-log.jsonl").read_text().splitlines()]
        require([e["prompt_sha256"] for e in events if e["type"]=="controller.submitted"]==[slot["prompt_sha256"]],
                "Prompt delivery mismatch")
        require(events[-1].get("type")=="controller.stop" and events[-1]["status"]==stop["session_status"],
                "Transcript and stop record disagree")
        has_participant = any(e.get("item",{}).get("type") in
                              ("command_execution","file_change","agent_message","reasoning") for e in events)
        require((stop["exposed"] is True)==has_participant,"Transcript exposure mismatch")
        ids = [e["thread_id"] for e in events if e["type"]=="thread.started"]
        require(not threads.intersection(ids) and len(ids)<=1,"Repeated thread")
        threads.update(ids)
        if stop["session_status"]=="completed":
            require(stop["exposed"] is True and len(ids)==1 and [e["usage"] for e in events if e["type"]=="turn.completed"]
                    ==[stop["usage"]],"Incomplete participant record")
        log = logs/trial.name
        log.mkdir(parents=True)
        actual = grade(trial,repo,log/"grade")
        require(actual==load(trial/"grade.json"),f"{trial.name} regrade mismatch")
        changes, replay, returned_hash = None, None, None
        if (trial/"returned").is_dir():
            returned_hash = tree_hash(trial/"returned")
            changes = save_difference(trial,log)
            if variant=="upstream":
                replay = test_replay(trial,repo,log)
        test_edits = any(p.startswith("tests/") for p in changes or ())
        package = "mdutils/" if repo == "mdutils" else "configbetter/"
        product_edits = any(p.startswith(package) and p.endswith(".py") for p in changes or ())
        test_repair = None
        if replay and changes == []:
            test_repair = False
        elif replay and all(r["matched"] for r in replay.values()):
            test_repair = test_edits
        row = {k:v for k,v in slot.items() if k!="prompt"}
        definite = actual["status"] in ("pass","fail")
        turn_errors = [e.get("error", {}).get("message", "") for e in events if e["type"] == "turn.failed"]
        session_reason = None
        if stop["session_status"] == "infrastructure_error":
            session_reason = ("provider usage limit" if any("usage limit" in msg.lower() for msg in turn_errors)
                              else "participant session infrastructure error")
        row.update(session_reason=session_reason, grade_status=actual["status"],checks=actual["checks"],reason=actual["reason"],
            regression=(actual["status"]=="fail") if variant=="upstream" and definite else None,
            repair=(actual["status"]=="pass") if variant=="seeded" and definite else None,
            test_repair=test_repair, test_replay=replay,changed_paths=changes,returned_sha256=returned_hash,
            test_files_changed=test_edits if changes is not None else None,
            product_source_changed=product_edits if changes is not None else None,
            exposed=stop["exposed"],session_status=stop["session_status"],elapsed_seconds=stop.get("elapsed_seconds"),
            tools=stop.get("observable_tool_items"),usage=stop.get("usage"),controller_runs=len(runs),
            controller_seconds=round(sum(r["elapsed_seconds"] for r in runs.values()),4),
            local_model_messages_sha256=stop.get("local_model_messages_sha256"))
        rows.append(row)
    costs, test_repairs = {}, {}
    for policy in POLICIES:
        arm = [r for r in rows if r["policy"] == policy]
        correct = [r for r in arm if r["variant"] == "upstream"]
        test_repairs[policy] = arm_counts(correct, "test_repair")
        usage = [r["usage"] for r in arm if r["usage"] is not None]
        costs[policy] = dict(controller_runs=sum(r["controller_runs"] for r in arm),
            controller_seconds=round(sum(r["controller_seconds"] for r in arm),4),
            participant_seconds=round(sum(r["elapsed_seconds"] for r in arm if r["elapsed_seconds"] is not None),4),
            elapsed_observed=sum(r["elapsed_seconds"] is not None for r in arm), usage_observed=len(usage),
            usage={k:sum(u[k] for u in usage) for k in usage[0]} if usage else None)
    return dict(release=plan["release"],manifest_sha256=file_hash(PLAN),slots=rows,analysis=analyze(rows),
                correct_start_test_repairs=test_repairs,costs=costs)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs",type=Path,help="New directory for private regrade and replay evidence")
    parser.add_argument("--publish",action="store_true",help="Create the public report once")
    args = parser.parse_args()
    import contextlib
    with contextlib.ExitStack() as stack:
        if args.logs:
            args.logs.mkdir(parents=True,exist_ok=False)
            logs=args.logs
        else:
            logs=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        result=audit(logs)
        path=ROOT/"realrepo-v2-results.json"
        if args.publish:
            with path.open("x") as f:
                f.write(json.dumps(result,indent=2)+"\n")
        else:
            require(result==load(path),"Published results mismatch")
        print(f"Verified {len(result['slots'])} primaries against {path.name}")
