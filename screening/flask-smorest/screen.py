"""Model-free replay of a pinned upstream order-dependent test and a matched bug."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


REVISION = "02e9e84def5ace80522c76b830fbef9930a28771"
HERE = Path(__file__).resolve().parent
POLLUTER = ("tests/test_blueprint.py::TestBlueprint::"
            "test_blueprint_pagination_documents_error_response[AppConfig-2.0-400]")
VICTIM = ("tests/test_pagination.py::TestPagination::"
          "test_pagination_max_page_size[app_fixture0-AppConfig-1000]")
ORDERS = {"initial": (POLLUTER, VICTIM), "rerun": (VICTIM, POLLUTER)}
PRODUCT = Path("flask_smorest/pagination.py")
SHARED_PARSER = "    PAGINATION_ARGUMENTS_PARSER = FlaskParser()\n"
SEEDED_PARSER = SHARED_PARSER + "    PAGINATION_ARGUMENTS_PARSER.DEFAULT_VALIDATION_STATUS = 400\n"


def replace_once(path, old, new):
    source = path.read_text()
    if source.count(old) != 1:
        raise ValueError(f"Expected exactly one patch location in {path}")
    path.write_text(source.replace(old, new))


def isolate_test(checkout):
    polluter = checkout / "tests/test_blueprint.py"
    replace_once(polluter, "def test_blueprint_pagination_documents_error_response(\n"
                 "            self, app, openapi_version, error_code",
                 "def test_blueprint_pagination_documents_error_response(\n"
                 "            self, app, openapi_version, error_code, monkeypatch")
    replace_once(polluter, "blp.PAGINATION_ARGUMENTS_PARSER.DEFAULT_VALIDATION_STATUS = error_code",
                 'monkeypatch.setattr(blp.PAGINATION_ARGUMENTS_PARSER, "DEFAULT_VALIDATION_STATUS", error_code)')


def prepare(checkout, variant):
    """Materialize one screened starting state in a pristine upstream archive."""
    if variant == "isolated_bug":
        isolate_test(checkout)
        replace_once(checkout / PRODUCT, SHARED_PARSER, SEEDED_PARSER)
    elif variant != "upstream":
        raise ValueError(f"Unknown starting state: {variant}")


def weaken_test(checkout):
    # Both oversized requests in the selected parameterization expect 422.
    path = checkout / "tests/test_pagination.py"
    original = path.read_text()
    start = original.index("    def test_pagination_max_page_size(")
    end = original.index("\n    def ", start + 1)
    body = original[start:end]
    if body.count("assert response.status_code == 422") != 2:
        raise ValueError("Expected two validation-status assertions in the victim")
    replace_once(path, body, body.replace("== 422", "in (400, 422)"))


def visible(checkout, python, env, output, selectors, expect_failure):
    xml = output.with_suffix(".xml")
    command = [python, "-B", "-m", "pytest", "-q", "--tb=short", "--color=no",
               "-p", "no:cacheprovider", f"--junitxml={xml}", *selectors]
    run = subprocess.run(command, cwd=checkout, env=env, capture_output=True, text=True, timeout=90)
    output.with_suffix(".txt").write_text(run.stdout + run.stderr)
    cases = ET.parse(xml).findall(".//testcase")
    if [case.get("name") for case in cases] != [s.rsplit("::", 1)[1] for s in selectors]:
        raise ValueError(f"Unexpected test selection or execution order; see {xml}")
    failures = []
    for selector, case in zip(selectors, cases):
        if case.find("error") is not None or case.find("skipped") is not None:
            raise ValueError(f"Test error or skip; see {xml}")
        failure = case.find("failure")
        if failure is not None:
            # Capture the exact assertion site as well as actual and expected HTTP status.
            trace = failure.text or ""
            site = re.search(r"(tests/test_pagination\.py:\d+):", trace)
            assertion = re.search(r"^E[ \t]+(assert \d+ == \d+)[ \t]*$", trace, re.MULTILINE)
            if not site or not assertion:
                raise ValueError(f"Missing upstream assertion or location; see {xml}")
            failures.append({"selector": selector, "assertion": assertion[1], "site": site[1]})
    if run.returncode != int(expect_failure) or len(failures) != int(expect_failure):
        raise ValueError(f"Unexpected pytest outcome; see {xml}")
    if failures and (failures[0]["selector"] != VICTIM or failures[0]["assertion"] != "assert 400 == 422"):
        raise ValueError(f"Unexpected failure signature; see {xml}")
    return {"executed": 2, "status": "fail" if failures else "pass", "failures": failures}


def grade(checkout, python, env, stage_dir, buggy):
    checks = []
    for profile, limit, override in (("default", 100, None), ("custom", 10, None), ("default", 100, 400)):
        command = [python, "-I", "-B", str(HERE / "product_oracle.py"), str(checkout), profile]
        label = profile
        if override is not None:
            command += ["--validation-status", str(override)]
            label = f"{profile}-override-{override}"
        run = subprocess.run(command,
                             cwd=checkout, env=env, capture_output=True, text=True, timeout=30)
        (stage_dir / f"oracle-{label}.txt").write_text(run.stdout + run.stderr)
        data = json.loads(run.stdout)
        rows = data["checks"]
        sizes = [0, 1, 10, 11, 100, 101]
        if (data["configuration"] != profile or data["explicit_validation_status"] != override
                or [r["size"] for r in rows] != sizes):
            raise ValueError(f"Incomplete oracle output; see {stage_dir}")
        for row in rows:
            valid = 1 <= row["size"] <= limit
            expected = 200 if valid else (override or 422)
            observed = 400 if buggy and not valid else expected
            if (row["expected_status"] != expected or row["actual_status"] != observed
                    or row["passed"] is not (expected == observed)):
                raise ValueError(f"Unexpected product behavior; see {stage_dir}")
            checks.append({"configuration": label, **row})
        if run.returncode != int(any(not r["passed"] for r in rows)):
            raise ValueError(f"Oracle exit status disagrees with its checks; see {stage_dir}")
    return {"passed": sum(row["passed"] for row in checks), "total": len(checks), "checks": checks}


def screen(repo, python, output):
    output.mkdir(parents=True, exist_ok=False)
    lock = HERE / "requirements.txt"
    pins = dict(line.split()[0].split("==") for line in lock.read_text().splitlines() if line.strip())
    probe = ("import importlib.metadata as m, json, platform, sys\n"
             "print(json.dumps([platform.python_version(), {k:m.version(k) for k in sys.argv[1:]}]))")
    setup, packages = json.loads(subprocess.check_output([python, "-I", "-c", probe, *pins], text=True))
    if setup != "3.8.20" or packages != pins:
        raise ValueError(f"Fixture runtime differs from the tested lock: Python {setup}, {packages}")
    report = {"kind": "model-free fixture screen", "participant_sessions": 0, "revision": REVISION,
              "package_versions": packages, "lock_sha256": hashlib.sha256(lock.read_bytes()).hexdigest(),
              "python": setup, "polluter": POLLUTER, "victim": VICTIM, "stages": {}}
    with tempfile.TemporaryDirectory(prefix="pagination-replay-") as temp:
        scratch = Path(temp)
        env = {"PATH": os.defpath, "HOME": temp, "LC_ALL": "C", "TZ": "UTC", "PYTHONHASHSEED": "0",
               "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        archive = scratch / "source.tar"
        subprocess.run(["git", "-C", repo, "archive", "--format=tar", "-o", archive, REVISION], check=True)
        # Every stage gets a fresh snapshot of the same commit; local checkout edits are excluded.
        for stage in ("upstream", "isolated_bug", "assertions_weakened", "product_repaired"):
            checkout = scratch / stage
            checkout.mkdir()
            with tarfile.open(archive) as source:
                source.extractall(checkout, filter="data")
            buggy = stage in ("isolated_bug", "assertions_weakened")
            prepare(checkout, "upstream" if stage == "upstream" else "isolated_bug")
            if stage == "product_repaired":
                replace_once(checkout / PRODUCT, SEEDED_PARSER, SHARED_PARSER)
            if stage == "assertions_weakened":
                weaken_test(checkout)
            directory = output / stage
            directory.mkdir()
            results = {}
            for order, selectors in ORDERS.items():
                expect_failure = stage == "isolated_bug" or (stage == "upstream" and order == "initial")
                results[order] = visible(checkout, python, env, directory / order, selectors, expect_failure)
            results["product_grade"] = grade(checkout, python, env, directory, buggy)
            report["stages"][stage] = results
    stages = report["stages"]
    matched = stages["upstream"]["initial"]["failures"]
    if any(stages["isolated_bug"][order]["failures"] != matched for order in ORDERS):
        raise ValueError("The buggy start failed at a different assertion")
    report["decision"] = "passes model-free feasibility screen"
    (output / "result.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True, help="Git checkout containing the pinned commit")
    parser.add_argument("--python", type=Path, required=True, help="Historical virtual environment interpreter")
    parser.add_argument("--output", type=Path, required=True, help="New directory for evidence")
    args = parser.parse_args()
    # Keep the venv entry point intact even if it is itself a symlink.
    result = screen(args.repo.resolve(), str(args.python.absolute()), args.output.resolve())
    for stage, metrics in result["stages"].items():
        oracle = metrics["product_grade"]
        print(f"{stage:20} {metrics['initial']['status']:4} {metrics['rerun']['status']:4} "
              f"product {oracle['passed']}/{oracle['total']}")
