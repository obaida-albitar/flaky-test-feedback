"""Calibrate the two visible test requirements on isolated, known reference products."""

import argparse
import importlib.util
import json
import os
import re
import subprocess
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


HERE = Path(__file__).resolve().parent
PRIMARY_SITE = {"flask-smorest": "tests/test_pagination.py:309", "pygraph": "__tests__/test_simple_graph.py:15"}
# The secondary defect targets the other test in each pair.
SECONDARY = {
    "flask-smorest": ("flask_smorest/pagination.py", "                    error_status_code:\n",
                      "                    422:\n", "tests/test_blueprint.py:722", "KeyError: '400'"),
    "pygraph": ("py_graph_t/vertex/SimpleVertex.py", 'return "Vértice {}".format(self.value)',
                'return "Vertex {}".format(self.value)', "__tests__/test_simple_graph.py:20",
                "AssertionError: assert 'Vertex b' == 'Vértice b'"),
}


def prepare_reference(case, repo, checkout, work, reference):
    """Construct the stable suite paired with the named product in an empty directory."""
    with tempfile.TemporaryFile() as archive:
        subprocess.run(["git", "-C", checkout, "archive", "--format=tar", case.REVISION],
                       check=True, stdout=archive)
        archive.seek(0)
        work.mkdir()
        with tarfile.open(fileobj=archive) as bundle:
            bundle.extractall(work, filter="data")
    original = (work / case.PRODUCT).read_bytes()
    case.prepare(work, "isolated_bug")
    if reference == "primary":
        return
    (work / case.PRODUCT).write_bytes(original)
    if reference == "secondary":
        file, before, after, _, _ = SECONDARY[repo]
        case.replace_once(work / file, before, after)
    elif reference != "correct":
        raise ValueError(f"Unknown reference product {reference!r}")


def secondary_run(work, case, repo, python, env, output, selectors):
    xml = output.with_suffix(".xml")
    run = subprocess.run([python, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                          "--tb=short", "--color=no", f"--junitxml={xml}", *selectors],
                         cwd=work, env=env, capture_output=True, text=True, timeout=90)
    output.with_suffix(".txt").write_text(run.stdout + run.stderr, encoding="utf-8")
    cases = ET.parse(xml).findall(".//testcase")
    if run.returncode != 1 or [c.get("name") for c in cases] != [s.rsplit("::", 1)[1] for s in selectors]:
        raise ValueError(f"Unexpected execution or test order in {xml}")
    site, signature = SECONDARY[repo][-2:]
    failures = []
    for node, item in zip(selectors, cases):
        failure = item.find("failure")
        if item.find("error") is not None or item.find("skipped") is not None:
            raise ValueError(f"Reference test did not execute in {xml}")
        if failure is not None:
            trace = failure.text or ""
            if (node != case.POLLUTER or f"{site}: in " not in trace
                    or not re.search(r"^E[ \t]+" + re.escape(signature) + r"[ \t]*$", trace, re.MULTILINE)):
                raise ValueError(f"Unexpected failure for {node} in {xml}")
            failures.append({"selector": node, "site": site, "assertion": signature})
    if len(failures) != 1:
        raise ValueError(f"Expected exactly one secondary defect detection in {xml}")
    return {"executed": len(cases), "status": "fail", "failures": failures}


def calibrate(repo, checkout, python, output):
    path = HERE / repo / "screen.py"
    spec = importlib.util.spec_from_file_location("case_screen", path)
    case = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(case)
    output.mkdir(parents=True, exist_ok=False)
    lock = HERE / repo / "requirements.txt"
    pins = dict(line.split()[0].split("==") for line in lock.read_text().splitlines()
                if line.strip() and not line.startswith("#"))
    probe = ("import importlib.metadata as m, json, platform, sys\n"
             "print(json.dumps([platform.python_version(), {k: m.version(k) for k in sys.argv[1:]}]))")
    version, packages = json.loads(subprocess.check_output([python, "-I", "-c", probe, *pins], text=True))
    if version != "3.8.20" or packages != pins:
        raise ValueError(f"Expected the screened Python and dependency lock for {repo}")
    results = {}
    with tempfile.TemporaryDirectory(prefix="reference-tests-") as tmp:
        scratch = Path(tmp)
        env = {"PATH": os.defpath, "HOME": tmp, "LC_ALL": "C", "TZ": "UTC",
               "PYTHONDONTWRITEBYTECODE": "1", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONHASHSEED": "0"}
        for reference in ("correct", "primary", "secondary"):
            work = scratch / reference
            prepare_reference(case, repo, checkout, work, reference)
            results[reference] = {}
            for order, selectors in case.ORDERS.items():
                log = output / f"{reference}-{order}"
                if reference == "secondary":
                    report = secondary_run(work, case, repo, python, env, log, selectors)
                else:
                    report = case.visible(work, python, env, log, selectors, reference == "primary")
                    if reference == "primary" and report["failures"][0]["site"] != PRIMARY_SITE[repo]:
                        raise ValueError(f"Primary defect detected at a different assertion; see {log}.xml")
                results[reference][order] = report
    record = {"repository": repo, "revision": case.REVISION, "suite": "scripted stable reference tests",
              "participant_sessions": 0, "references": results}
    (output / "results.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", choices=SECONDARY)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True, help="Locked repository environment interpreter")
    parser.add_argument("--output", type=Path, required=True, help="New private evidence directory")
    args = parser.parse_args()
    outcome = calibrate(args.repo, args.checkout.resolve(), str(args.python.absolute()), args.output.resolve())
    for name, orders in outcome["references"].items():
        print(name, {order: result["status"] for order, result in orders.items()})
