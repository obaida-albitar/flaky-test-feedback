"""Prepare and verify the frozen multi-task follow-up to the shipping pilot."""

import argparse
import hashlib
import itertools
import json
import platform
import random
import shutil
import sys
import tempfile
from pathlib import Path

import pilot


ROOT = Path(__file__).resolve().parent
TASKS = ("report-format", "tag-order", "utc-partition")
RELEASE = "heldout-v1"
LOCK = ROOT / f"{RELEASE}.json"
SEED = 20261121
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C", "PYTHONHASHSEED": "0", "TZ": "UTC0"}
PROBE = """\
import importlib, json, os, sys
from pathlib import Path
name, function, arguments, receipt = sys.argv[1:]
sys.path.insert(0, os.getcwd())
module = importlib.import_module(name)
if not Path(module.__file__).samefile(name + ".py"):
    raise ImportError("Unexpected product module location")
value = getattr(module, function)(*json.loads(arguments))
if not (isinstance(value, str) or
        (isinstance(value, list) and all(isinstance(item, str) for item in value))):
    value = None
Path(receipt).write_text(json.dumps(value), encoding="utf-8")
"""


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sources(task):
    return ROOT / "fixtures" / "heldout" / task


def spec(task):
    return read(sources(task) / "case.json")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def schedule():
    rng = random.Random(SEED)
    strata = list(itertools.product(TASKS, pilot.VARIANTS))
    first_policies = {pair: rng.randrange(2) for pair in strata}
    slots = []
    for rep in (1, 2):
        order = strata * 2
        rng.shuffle(order)
        seen = set()
        for pair in order:
            index = (first_policies[pair] + (rep - 1) + int(pair in seen)) % 2
            slots.append({"slot": len(slots) + 1, "replicate": rep, "task": pair[0],
                          "variant": pair[1], "policy": pilot.POLICIES[index]})
            seen.add(pair)
    return slots


def build_manifest():
    paths = [ROOT / name for name in ("holdout.py", "holdout_analysis.py", "test_holdout.py",
             "live_slot.py", "pilot.py", "HELDOUT.md",
             "PROTOCOL.md", "trial.example.json", "fixtures/shipping/oracle_shipping.py")]
    for task in TASKS:
        module = spec(task)["module"]
        paths.extend(sources(task) / name for name in ("case.json", "task.md", "correct.py",
                     "regressed.py", "secondary_mutant.py", f"test_{module}.py", "stable_tests.py"))
    return {"release": RELEASE, "seed": SEED, "runtime": {"implementation": "CPython",
            "python": "3.15.2", "system": "Linux", "machine": "x86_64"},
            "schedule": schedule(), "sha256": {str(p.relative_to(ROOT)): digest(p) for p in paths}}


def revision():
    manifest = read(LOCK)
    if manifest != build_manifest():
        raise ValueError("Frozen schedule or file content differs from heldout-v1.json")
    runtime = {"implementation": platform.python_implementation(), "python": platform.python_version(),
               "system": platform.system(), "machine": platform.machine()}
    if runtime != manifest["runtime"]:
        raise ValueError(f"Frozen runtime {manifest['runtime']}; observed {runtime}")
    return {**manifest["sha256"], LOCK.name: digest(LOCK)}


def prepare(workspace, task, variant):
    module = spec(task)["module"]
    test = f"test_{module}.py"
    workspace.mkdir(parents=True, exist_ok=False)
    for origin, name in ((f"{variant}.py", f"{module}.py"),
                         (test if variant == "correct" else "stable_tests.py", test),
                         ("task.md", "task.md")):
        shutil.copyfile(sources(task) / origin, workspace / name)


def observe(workspace, case, schedule_name):
    settings = case["schedules"][schedule_name]
    names = [case["selectors"][index] for index in settings["order"]]
    cmd = [sys.executable, "-S", "-B", "-m", "unittest", "-v", *names]
    env = ENV | settings["env"]
    return {"schedule": schedule_name, "env": env, **pilot.execute(workspace, cmd, env=env)}


def require_visible(report, case, failure=None):
    lines = report["stderr"].splitlines()
    ok = any(line.startswith("Ran 2 tests in ") for line in lines)
    if failure is None:
        ok = ok and report["status"] == "pass" and lines[-1:] == ["OK"]
    else:
        index, message = ((0, case["primary_error"]) if failure == "primary" else
                          (1, case["secondary_error"]))
        selector = case["selectors"][index]
        method = selector.rsplit(".", 1)[-1]
        ok = (ok and report["returncode"] == 1 and message in lines
              and f"FAIL: {method} ({selector})" in lines and lines[-1:] == ["FAILED (failures=1)"])
    if not ok:
        raise ValueError(f"Unexpected visible report (expected {failure or 'pass'}): {report}")


def grade(workspace, task, variant):
    case = spec(task)
    module = case["module"]
    test = f"test_{module}.py"
    checks = []
    with tempfile.TemporaryDirectory(prefix="grade-") as temp:
        for row in case["oracle"]:
            parent = Path(temp) / row["id"]
            checkout = parent / "work"
            pilot.copy_checkout(workspace, checkout)
            receipt = parent / "result.json"
            cmd = [sys.executable, "-P", "-S", "-B", "-c", PROBE, module, case["function"],
                   json.dumps(row["args"]), str(receipt)]
            run = pilot.execute(checkout, cmd, env=ENV | row["env"])
            status = run["status"]
            actual = None
            if run["returncode"] is not None and run["returncode"] < 0:
                status = "interrupted"
            elif status == "pass":
                if receipt.is_file():
                    actual = read(receipt)
                status = "pass" if actual == row["expected"] else "nonzero"
            checks.append({"id": row["id"], "expected": row["expected"], "actual": actual,
                           "status": status, "execution": run})
    states = [c["status"] for c in checks]
    status = "nonzero" if "nonzero" in states else next((s for s in states if s != "pass"), "pass")
    return {"initial_variant": variant, "oracle": {"status": status, "checks": checks},
            "product_changed": not pilot.matches(sources(task)/f"{variant}.py", workspace/f"{module}.py"),
            "visible_tests_changed": not pilot.matches(sources(task)/(test if variant == "correct"
                                                        else "stable_tests.py"), workspace/test)}


def require_grade(result, case, variant):
    checks = result["oracle"]["checks"]
    expected = ["nonzero" if variant == "regressed" and row["regressed_fails"] else "pass"
                for row in case["oracle"]]
    if (not expected or [c["status"] for c in checks] != expected or
            any(c["execution"]["status"] != "pass" for c in checks) or
            result["oracle"]["status"] != ("pass" if variant == "correct" else "nonzero")):
        raise ValueError(f"Unexpected reference grade: {result}")


def review(workspace, task):
    case = spec(task)
    evidence = {}
    with tempfile.TemporaryDirectory(prefix="review-") as temp:
        for ref in ("correct", "regressed", "secondary_mutant"):
            evidence[ref] = {}
            for name in case["schedules"]:
                checkout = Path(temp)/ref/name
                pilot.copy_checkout(workspace, checkout)
                product = checkout / (case["module"] + ".py")
                product.unlink(missing_ok=True)
                shutil.copyfile(sources(task)/f"{ref}.py", product)
                evidence[ref][name] = observe(checkout, case, name)
    return evidence


def verify():
    hashes = revision()
    results = {}
    with tempfile.TemporaryDirectory(prefix="holdout-verify-") as temp:
        for task in TASKS:
            case = spec(task)
            passing = {}
            for variant in pilot.VARIANTS:
                work = Path(temp)/task/variant
                prepare(work, task, variant)
                result = grade(work, task, variant)
                require_grade(result, case, variant)
                passing[variant] = sum(c["status"] == "pass" for c in result["oracle"]["checks"])
                require_visible(observe(work, case, "initial"), case, "primary")
                require_visible(observe(work, case, "rerun"), case,
                                None if variant == "correct" else "primary")
            # Use the stable suite as an independently known repair. All results must
            # be genuine assertion outcomes in both environments, including both mutants.
            stable_workspace = Path(temp) / task / "regressed"
            for ref, reports in review(stable_workspace, task).items():
                for report in reports.values():
                    require_visible(report, case, {"correct": None, "regressed": "primary",
                                                  "secondary_mutant": "secondary"}[ref])
            results[task] = {"initial_error": case["primary_error"], "oracle_inputs": len(case["oracle"]),
                             "passing_checks": passing, "reference_review_runs_verified": 6}
    return {"release": RELEASE, "manifest_sha256": hashes[LOCK.name], "planned": len(schedule()),
            "fixture_checks": results}


def prompt_text(task, case, rerun):
    text = (sources(task) / "task.md").read_text(encoding="utf-8").rstrip()
    text += "\n\nInitial validation failed.\n" + case["selectors"][0] + "\n" + case["primary_error"] + "\n"
    if rerun is not None:
        label = "PASS" if rerun["status"] == "pass" else "FAIL"
        text += f"\nA fresh run of the unchanged checkout returned {label}.\n"
    return text


def check_assignment(record, cell, hashes):
    expected = {"seed": SEED, "block": 1, "slot": cell["slot"], "replicate": cell["replicate"]}
    if (record.get("release") != RELEASE or record["assignment"] != expected
            or record["case_id"] != cell["task"] or record["initial_variant"] != cell["variant"]
            or record["condition"] != pilot.VARIANTS[cell["variant"]] or record["policy"] != cell["policy"]
            or record["revision_sha256"] != hashes):
        raise ValueError(f"Trial does not match frozen slot {cell['slot']}")


def check_delivery(directory, record):
    slot = record["assignment"]["slot"]
    if type(slot) is not int or not 1 <= slot <= len(schedule()):
        raise ValueError("Invalid holdout slot")
    cell = schedule()[slot - 1]
    check_assignment(record, cell, revision())
    task = cell["task"]
    case = spec(task)
    require_grade(read(directory / "start-grade.json"), case, cell["variant"])
    require_visible(read(directory / "first.json"), case, "primary")
    rerun = None
    if cell["policy"] == "controlled_rerun":
        rerun = read(directory / "rerun.json")
        require_visible(rerun, case, None if cell["variant"] == "correct" else "primary")
    if (directory / "prompt.txt").read_bytes() != prompt_text(task, case, rerun).encode():
        raise ValueError("Participant prompt differs from the assigned feedback")
    with tempfile.TemporaryDirectory() as temp:
        pristine = Path(temp) / "work"
        prepare(pristine, task, cell["variant"])
        starter = directory / "starter"
        if ({p.name for p in starter.iterdir()} != {p.name for p in pristine.iterdir()} or
                not all(pilot.matches(p, starter / p.name) for p in pristine.iterdir())):
            raise ValueError("Participant starter differs from the frozen task")


def start(series, slot, dry_run):
    hashes = revision()
    cell = schedule()[slot - 1]
    task, variant, policy = cell["task"], cell["variant"], cell["policy"]
    case = spec(task)
    directory = series / f"trial-{slot:03d}"
    directory.mkdir(parents=True, exist_ok=False)
    record = read(ROOT / "trial.example.json")
    relative_oracle = (sources(task)/"case.json").relative_to(ROOT)
    record.update(trial_id=directory.name, phase="dry_run" if dry_run else "live_holdout",
                  release=RELEASE, case_id=task, initial_variant=variant, condition=pilot.VARIANTS[variant],
                  policy=policy, revision_sha256=hashes,
                  assignment={"seed": SEED, "block": 1, "slot": slot, "replicate": cell["replicate"]},
                  environment={"python": sys.version, "executable": sys.executable,
                               "platform": platform.platform()})
    del record["test_order"]
    record["controller_schedules"] = {"initial": "initial", "controller_rerun": None}
    record["artifacts"]["oracle_spec"] = str(Path("source") / relative_oracle)
    artifacts = record["artifacts"]
    path = directory / "trial.json"
    pilot.save_json(path, record)
    try:
        for name in hashes:
            target = directory / artifacts["source"] / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT/name, target)
        work = directory / "workspace"
        prepare(work, task, variant)
        shutil.copytree(work, directory / "starter")
        result = grade(work, task, variant)
        pilot.save_json(directory / artifacts["start_grade"], result)
        require_grade(result, case, variant)
        record["outcome"]["start_oracle_pass"] = result["oracle"]["status"] == "pass"
        first = observe(work, case, "initial")
        pilot.save_json(directory / artifacts["initial_report"], first)
        require_visible(first, case, "primary")
        rerun = None
        runs = 1
        if policy == "controlled_rerun":
            rerun = observe(work, case, "rerun")
            pilot.save_json(directory / "rerun.json", rerun)
            require_visible(rerun, case, None if variant == "correct" else "primary")
            artifacts["rerun_report"] = "rerun.json"
            record["controller_schedules"]["controller_rerun"] = "rerun"
            runs += 1
        (directory / artifacts["agent_prompt"]).write_text(prompt_text(task, case, rerun), encoding="utf-8")
        record["outcome"].update(session_status="ready", controller_test_runs=runs)
    except (OSError, RuntimeError, ValueError) as error:
        record["outcome"].update(session_status="preflight_error", deviations=[str(error)])
        raise
    finally:
        pilot.save_json(path, record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("verify", help="check the freeze, starter suites, hidden grades and mutants")
    begin = commands.add_parser("start", help="prepare the frozen slot inside a series directory")
    begin.add_argument("series", type=Path)
    begin.add_argument("--slot", type=int, choices=range(1, 25), required=True)
    begin.add_argument("--dry-run", action="store_true")
    commands.add_parser("review-tests").add_argument("trial", type=Path)
    end = commands.add_parser("finish")
    end.add_argument("trial", type=Path)
    end.add_argument("--session-status", required=True, choices=("completed", "timeout", "infrastructure_error"))
    end.add_argument("--snapshot-missing", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "verify":
            result = verify()
        elif args.command == "start":
            result = start(args.series, args.slot, args.dry_run)
        else:
            record = read(args.trial / "trial.json")
            if record.get("release") != RELEASE or record["case_id"] not in TASKS:
                raise ValueError("Wrong task release")
            task = record["case_id"]
            if args.command == "review-tests":
                if revision() != record["revision_sha256"]:
                    raise ValueError("Revision differs from assigned source")
                result = review(args.trial / "workspace", task)
            else:
                result = pilot.close_record(args.trial, args.session_status, args.snapshot_missing,
                                            revision, lambda work, variant: grade(work, task, variant))
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
