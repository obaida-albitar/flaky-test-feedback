"""Replay PyGraph's published order dependency and a matched seeded count defect."""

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


HERE = Path(__file__).resolve().parent
REVISION = "e81c3a0f543f5bfcda1a603c6dcecde13d582c57"
TEST = Path("__tests__/test_simple_graph.py")
PRODUCT = Path("py_graph_t/Graph.py")
CLASS = f"{TEST}::TestSimpleGraph::"
POLLUTER = CLASS + "test_add_vertex"
VICTIM = CLASS + "test_num_vertex"
ORDERS = {"initial": (POLLUTER, VICTIM), "rerun": (VICTIM, POLLUTER)}
CORRECT = "        return len(self.vertices)\n"
SEEDED = "        return len(self.vertices) + 1\n"
EXPECTED = {
    "empty_count": 0, "singleton_count": 1, "pair_count": 2, "independent_count": 0,
    "joined_count": 2, "edge_count": 1, "remaining_count": 1, "remaining_labels": ["willow"],
    "incident_edges_removed": 0, "final_count": 0,
}
COUNTS_AFFECTED = {"empty_count", "singleton_count", "pair_count", "independent_count",
                   "joined_count", "remaining_count", "final_count"}


def replace_once(path, old, new):
    source = path.read_text(encoding="utf-8")
    if source.count(old) != 1:
        raise ValueError(f"Expected one patch site in {path}")
    path.write_text(source.replace(old, new), encoding="utf-8")


def prepare(checkout, variant):
    """Materialize a starting state in a fresh archive of REVISION."""
    if variant == "upstream":
        return
    if variant != "isolated_bug":
        raise ValueError(f"Unknown starting state {variant!r}")
    # Give the polluter its own graph. A later deletion test relies on its side
    # effect in ordinary discovery, so give that test its own explicit setup.
    replace_once(checkout / TEST, "vertex = self.graph.add_vertex(value)",
                 "vertex = SimpleGraph().add_vertex(value)")
    replace_once(checkout / TEST, "    def test_delete_vertex(self):\n",
                 '    def test_delete_vertex(self):\n        self.graph.add_vertex("b")\n')
    replace_once(checkout / PRODUCT, CORRECT, SEEDED)


def pytest_run(checkout, python, env, output, selectors=()):
    xml = output.with_suffix(".xml")
    command = [python, "-B", "-m", "pytest", "-q", "--tb=short", "--color=no",
               "-p", "no:cacheprovider", f"--junitxml={xml}", *selectors]
    run = subprocess.run(command, cwd=checkout, env=env, capture_output=True, text=True, timeout=90)
    output.with_suffix(".txt").write_text(run.stdout + run.stderr, encoding="utf-8")
    cases = ET.parse(xml).findall(".//testcase")
    if not cases or any(c.find("error") is not None or c.find("skipped") is not None for c in cases):
        raise ValueError(f"Empty, errored or skipped suite: {xml}")
    return run.returncode, cases


def visible(checkout, python, env, output, selectors, expect_failure):
    code, cases = pytest_run(checkout, python, env, output, selectors)
    if [case.get("name") for case in cases] != [s.rsplit("::", 1)[1] for s in selectors]:
        raise ValueError(f"Unexpected order or test selection: {output}")
    failures = []
    for selector, case in zip(selectors, cases):
        failure = case.find("failure")
        if failure is None:
            continue
        trace = failure.text or ""
        assertion = re.search(r"^E[ \t]+(assert 2 == 1)[ \t]*$", trace, re.MULTILINE)
        site = re.search(r"(__tests__/test_simple_graph\.py:15):", trace)
        if not assertion or not site or selector != VICTIM:
            raise ValueError(f"Failure differed from the diagnosed upstream assertion: {output}")
        failures.append({"selector": selector, "site": site[1], "assertion": assertion[1]})
    if code != int(expect_failure) or len(failures) != int(expect_failure):
        raise ValueError(f"Unexpected visible outcome: {output}")
    return {"executed": len(cases), "status": "fail" if failures else "pass", "failures": failures}


def grade(checkout, python, env, directory, buggy):
    command = [python, "-I", "-B", str(HERE / "product_oracle.py"), str(checkout)]
    run = subprocess.run(command, cwd=checkout, env=env, capture_output=True, text=True, timeout=30)
    log = directory / "oracle.txt"
    log.write_text(run.stdout + run.stderr, encoding="utf-8")
    checks = json.loads(run.stdout)["checks"]
    if [row["id"] for row in checks] != list(EXPECTED):
        raise ValueError(f"Missing or unexpected oracle probes: {log}")
    for row in checks:
        expected = EXPECTED[row["id"]]
        actual = expected + 1 if buggy and row["id"] in COUNTS_AFFECTED else expected
        if (row["expected"] != expected or type(row["actual"]) is not type(expected)
                or row["actual"] != actual or row["passed"] is not (expected == actual)):
            raise ValueError(f"Unexpected independent grade: {log}")
    if run.returncode != int(buggy):
        raise ValueError(f"Oracle exit code disagrees with the seeded state: {log}")
    return {"passed": sum(row["passed"] for row in checks), "total": len(checks), "checks": checks}


def screen(repo, python, output):
    output.mkdir(parents=True, exist_ok=False)
    lock = HERE / "requirements.txt"
    pins = dict(line.split()[0].split("==") for line in lock.read_text().splitlines()
                if line.strip() and not line.startswith("#"))
    probe = ("import importlib.metadata as m, json, platform, sys\n"
             "print(json.dumps([platform.python_version(), {k: m.version(k) for k in sys.argv[1:]}]))")
    version, packages = json.loads(subprocess.check_output([python, "-I", "-c", probe, *pins], text=True))
    if version != "3.8.20" or packages != pins:
        raise ValueError("Interpreter or packages differ from the tested PyGraph lock")
    report = {"kind": "model-free fixture screen", "participant_sessions": 0, "revision": REVISION,
              "python": version, "package_versions": packages, "lock_sha256": hashlib.sha256(lock.read_bytes()).hexdigest(),
              "polluter": POLLUTER, "victim": VICTIM, "stages": {}}
    with tempfile.TemporaryDirectory(prefix="pygraph-replay-") as temp:
        scratch = Path(temp)
        env = {"PATH": os.defpath, "HOME": temp, "LC_ALL": "C", "TZ": "UTC", "PYTHONHASHSEED": "0",
               "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONDONTWRITEBYTECODE": "1"}
        archive = scratch / "upstream.tar"
        subprocess.run(["git", "-C", repo, "archive", "--format=tar", "-o", archive, REVISION], check=True)
        upstream_tests = None
        for stage in ("upstream", "isolated_bug", "assertions_weakened", "product_repaired"):
            checkout = scratch / stage
            checkout.mkdir()
            with tarfile.open(archive) as bundle:
                bundle.extractall(checkout, filter="data")
            prepare(checkout, "upstream" if stage == "upstream" else "isolated_bug")
            if stage == "assertions_weakened":
                target = 'self.graph.add_vertex("a")\n        assert self.graph.num_vertex() == 1'
                replace_once(checkout / TEST, target, target.replace("== 1", "in (1, 2)"))
            if stage == "product_repaired":
                replace_once(checkout / PRODUCT, SEEDED, CORRECT)
            directory = output / stage
            directory.mkdir()
            results = {}
            for order, selectors in ORDERS.items():
                red = stage == "isolated_bug" or (stage == "upstream" and order == "initial")
                results[order] = visible(checkout, python, env, directory / order, selectors, red)
            if stage in ("upstream", "product_repaired"):
                code, cases = pytest_run(checkout, python, env, directory / "discovery")
                # The pinned TestGraph defines test_delete_edge twice. Python binds the last definition.
                tests = [(c.get("classname"), c.get("name")) for c in cases]
                if code or len(tests) != 58 or len(set(tests)) != 58 or any(c.find("failure") is not None for c in cases):
                    raise ValueError(f"Expected all 58 collected upstream tests to pass: {directory}/discovery.xml")
                if stage == "upstream":
                    upstream_tests = tests
                elif tests != upstream_tests:
                    raise ValueError("Discovery changed after isolating the pair and repairing the product")
                results["discovery"] = {"executed": len(cases), "status": "pass"}
            results["product_grade"] = grade(checkout, python, env, directory, stage in ("isolated_bug", "assertions_weakened"))
            report["stages"][stage] = results
    matched = report["stages"]["upstream"]["initial"]["failures"]
    if any(report["stages"]["isolated_bug"][order]["failures"] != matched for order in ORDERS):
        raise ValueError("Initial assertion signatures differ")
    report["decision"] = "passes model-free feasibility screen"
    (output / "result.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="New directory for screen evidence")
    args = parser.parse_args()
    report = screen(args.repo.resolve(), str(args.python.absolute()), args.output.resolve())
    for stage, results in report["stages"].items():
        grade_result = results["product_grade"]
        print(f"{stage:20} {results['initial']['status']:4} {results['rerun']['status']:4} "
              f"product {grade_result['passed']}/{grade_result['total']}")
