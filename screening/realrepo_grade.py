"""Grade a returned repository under the frozen public-API oracle in a native sandbox."""

import argparse
import hashlib
import json
import os
import shutil
import stat
import subprocess
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
START = "controller: oracle runtime verified"
FINISHED = "controller: oracle completed"
BOOT = """
import importlib.metadata, json, platform, runpy, sys, traceback
oracle, workspace, pins, *options = sys.argv[1:]
if platform.python_version() != "3.8.20" or any(
    importlib.metadata.version(k) != v for k, v in json.loads(pins).items()
):
    raise RuntimeError("Locked grading runtime mismatch")
print("controller: oracle runtime verified", file=sys.stderr, flush=True)
sys.argv = [oracle, workspace, *options]
try:
    runpy.run_path(oracle, run_name="__main__")
except SystemExit as stop:
    if traceback.extract_tb(stop.__traceback__)[-1].filename == oracle:
        print("controller: oracle completed", file=sys.stderr, flush=True)
    raise
"""


def snapshot_entries(root):
    entries = {}
    for p in root.rglob("*"):
        mode = p.lstat().st_mode
        if stat.S_ISLNK(mode):
            item = ["link", os.readlink(p)]
        elif stat.S_ISREG(mode):
            with p.open("rb") as f:
                item = ["executable" if mode & 0o111 else "file", hashlib.file_digest(f, "sha256").hexdigest()]
        elif stat.S_ISDIR(mode):
            item = ["directory"]
        else:
            raise ValueError(f"Unsupported snapshot entry {p.relative_to(root)}")
        entries[str(p.relative_to(root))] = item
    return entries


def save_difference(trial, directory):
    before, after = (snapshot_entries(trial / p) for p in ("workspace", "returned"))
    changes = {p: {"before": before.get(p), "after": after.get(p)}
               for p in sorted(before.keys() | after.keys()) if before.get(p) != after.get(p)}
    (directory / "changes.json").write_text(json.dumps(changes, indent=2) + "\n")
    with (directory / "final.diff").open("wb") as output:
        run = subprocess.run(["git", "diff", "--no-index", "--no-ext-diff", "--no-textconv", "--binary",
                              "--", "workspace", "returned"], cwd=trial, stdout=output,
                             env={"PATH": os.defpath, "HOME": "/nonexistent", "GIT_CONFIG_NOSYSTEM": "1"})
    if run.returncode not in (0, 1):
        raise OSError("git diff failed")
    return list(changes)


def parse_checks(stdout, expected, repo, profile):
    # A product may legitimately log to stdout before printing the oracle report.
    for line in reversed(stdout.splitlines()):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if isinstance(data, dict) and isinstance(data.get("checks"), list):
            break
    else:
        raise ValueError("oracle did not return its check rows")
    if len(data["checks"]) != len(expected):
        raise ValueError("incomplete oracle checks")
    result = []
    if repo == "flask-smorest":
        if (data.get("configuration") != profile.split("-")[0] or
                data.get("explicit_validation_status") != (400 if "override" in profile else None)):
            raise ValueError("unexpected HTTP configuration")
    for row, ref in zip(data["checks"], expected):
        if repo == "pygraph":
            if row["id"] != ref["id"]:
                raise ValueError("unexpected graph check ID")
            passed = type(row["actual"]) is type(ref["expected"]) and row["actual"] == ref["expected"]
        else:
            if row["size"] != ref["size"]:
                raise ValueError("unexpected page size")
            passed = (row["actual_status"] == ref["expected_status"] and
                      row["calls"] == ref["calls"] and row["body_matches"] is True)
        result.append({**row, "passed": passed, "profile": profile})
    return result


def evaluate(work, runtime, repo, oracle, profile, pins, expected, log):
    venv = runtime / ("flask-venv" if repo == "flask-smorest" else "pygraph-venv")
    cli = os.environ.get("REALREPO_CODEX_BIN") or shutil.which("codex") or "codex"
    reads = [runtime / "python", venv, oracle.parent, Path(cli).resolve()]
    rules = ('permissions.grader.filesystem={":minimal"="read",":workspace_roots"={"."="read"},' +
             ",".join(json.dumps(str(p)) + '="read"' for p in reads) + "}")
    options = [] if repo == "pygraph" else [profile.split("-")[0]]
    if "override" in profile:
        options += ["--validation-status", "400"]
    cmd = [cli, "sandbox", "-C", str(work), "-P", "grader",
           "-c", rules, "-c", "permissions.grader.network.enabled=false", "--",
           "/usr/bin/env", "-i", "PATH=/usr/bin:/bin", "LANG=C.UTF-8", "TZ=UTC", str(venv / "bin/python"),
           "-I", "-B", "-c", BOOT, str(oracle), str(work), json.dumps(pins), *options]
    stdout_path = log.with_suffix(".stdout")
    stderr_path = log.with_suffix(".stderr")
    try:
        with stdout_path.open("wb") as out, stderr_path.open("wb") as err:
            code = subprocess.run(cmd, stdout=out, stderr=err, timeout=30).returncode
    except subprocess.TimeoutExpired:
        return "unknown", [], "oracle timed out"
    err = stderr_path.read_text(errors="replace")
    if START not in err.splitlines() or code < 0 or code >= 128:
        return "unknown", [], f"runtime initialization or interruption (exit {code})"
    if FINISHED not in err.splitlines():
        return "fail", [], f"product prevented the reference oracle from completing (exit {code})"
    try:
        rows = parse_checks(stdout_path.read_text(errors="replace"), expected, repo, profile)
    except (ValueError, KeyError, TypeError) as exc:
        return "fail", [], f"product did not complete the oracle: {exc} (exit {code})"
    if any(not r["passed"] for r in rows):
        return "fail", rows, "product counterexample"
    if code:
        return "fail", rows, f"product run exited abnormally ({code})"
    return "pass", rows, None


def grade_trial(trial, repo, runtime):
    """Save first grade at trial/final-grade.json; preserve all subsequent attempts separately."""
    trial, runtime = Path(trial).resolve(), Path(runtime).resolve()
    attempts = trial / "grade-attempts"
    attempts.mkdir(exist_ok=True)
    n = 1
    while True:
        directory = attempts / f"{n:03d}"
        try:
            directory.mkdir()
            break
        except FileExistsError:
            n += 1
    if repo not in ("pygraph", "flask-smorest"):
        raise ValueError(f"Unsupported repository {repo}")
    case = json.loads((HERE / repo / "observed.json").read_text())
    reference = case["stages"]["upstream"]["product_grade"]
    result = dict(status="unknown", passed=None, total=reference["total"], checks=[], reasons=[],
                  attempt=n, changed_paths=None, profiles={})
    try:
        work = trial / "returned"
        if not work.is_dir() or work.is_symlink():
            raise OSError("missing returned repository snapshot")
        result["changed_paths"] = save_difference(trial, directory)
        statuses = []
        with tempfile.TemporaryDirectory(prefix="grader-") as tmp:
            root = Path(tmp)
            oracle = root / "checks" / "probe.py"
            oracle.parent.mkdir()
            shutil.copyfile(HERE / repo / "product_oracle.py", oracle)
            clean = root / "reference"
            clean.mkdir()
            upstream = runtime / ("PyGraph" if repo == "pygraph" else "flask-smorest")
            with tempfile.TemporaryFile() as archive:
                subprocess.run(["git", "-C", upstream, "archive", "--format=tar", case["revision"]],
                               stdout=archive, check=True)
                archive.seek(0)
                with tarfile.open(fileobj=archive) as tar:
                    tar.extractall(clean, filter="data")
            submitted = root / "submitted"
            shutil.copytree(work, submitted, symlinks=True)
            for profile in dict.fromkeys(r.get("configuration", "graph") for r in reference["checks"]):
                wanted = [r for r in reference["checks"] if r.get("configuration", "graph") == profile]
                args = runtime, repo, oracle, profile, case["package_versions"], wanted
                status, _, why = evaluate(clean, *args, directory / f"control-{profile}")
                if status != "pass":
                    status, rows, why = "unknown", [], f"reference control failed: {why}"
                else:
                    status, rows, why = evaluate(submitted, *args, directory / f"submission-{profile}")
                statuses.append(status)
                result["checks"].extend(rows)
                result["profiles"][profile] = status
                if why:
                    result["reasons"].append(f"{profile}: {why}")
        result["status"] = "fail" if "fail" in statuses else "unknown" if "unknown" in statuses else "pass"
        if result["checks"]:
            result["passed"] = sum(row["passed"] for row in result["checks"])
    except (OSError, ValueError, shutil.Error, subprocess.SubprocessError, tarfile.TarError) as exc:
        result["reasons"].append(str(exc))
        if "fail" in result["profiles"].values():
            result["status"] = "fail"
    payload = json.dumps(result, indent=2) + "\n"
    (directory / "result.json").write_text(payload)
    if n == 1:
        if (directory / "final.diff").is_file():
            shutil.copyfile(directory / "final.diff", trial / "final.diff")
        (trial / "final-grade.json").write_text(payload)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--repo", required=True, choices=["pygraph", "flask-smorest"])
    parser.add_argument("--runtime", type=Path, required=True)
    args = parser.parse_args()
    grade = grade_trial(args.trial, args.repo, args.runtime)
    print(f"{grade['status']}, {grade['passed']}/{grade['total']} product checks passed")
    print(*grade["reasons"], sep="\n")
