"""Rehearse a repository's native participant shell and historical Python without a model."""

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
PROBE = """
import json, os, pathlib, platform, shutil, socket, sys
from importlib import metadata
from pathlib import Path
work = Path.cwd()
interpreter, venv, paths_json, selectors_json = sys.argv[1:]
def writable(directory):
    marker = Path(directory) / ".admission-write-canary"
    try:
        with marker.open("x") as stream: stream.write("ok")
    except (FileNotFoundError, PermissionError, OSError):
        return False
    marker.unlink()
    return True
def readable(path):
    try:
        with open(path, "rb") as stream: stream.read(1)
        return True
    except (FileNotFoundError, PermissionError):
        return False
try:
    netns = os.readlink("/proc/self/ns/net")
except OSError:
    netns = None
try:
    socket.socket(socket.AF_INET, socket.SOCK_STREAM).close()
    inet_denied = False
except PermissionError:
    inet_denied = True
print(json.dumps(dict(cwd=str(work), python=platform.python_version(), prefix=sys.prefix,
    pytest=metadata.version("pytest"), pytest_on_path=shutil.which("pytest"), executable=sys.executable,
    private_readable={k:readable(v) for k,v in json.loads(paths_json).items()},
    workspace_writable=writable(work), base_writable=writable(interpreter), venv_writable=writable(venv),
    net_namespace=netns, inet_socket_denied=inet_denied)), flush=True)
import pytest
sys.exit(pytest.main(["-q", "-p", "no:cacheprovider", "--color=no", *json.loads(selectors_json)]))
"""


def sandbox_prefix(codex, work, settings, env):
    return [codex, "sandbox", "-C", str(work), "-P", "participant",
            *(arg for item in settings for arg in ("-c", item)), "--", "/usr/bin/env", "-i",
            *(f"{k}={v}" for k, v in env.items())]


def provision(root, repo, runtime, codex):
    """Build the neutral, read-only runtime used by admission and participant commands."""
    repo_dir = HERE / repo
    tag = "flask" if repo == "flask-smorest" else "pygraph"
    base, venv, work = root / "interpreter", root / "environment", root / "work"
    shutil.copytree(runtime / "python", base, symlinks=True)
    subprocess.run([base / "bin/python3.8", "-m", "venv", venv], check=True)
    subprocess.run([venv / "bin/python", "-m", "pip", "--disable-pip-version-check", "--no-cache-dir",
                    "install", "--no-index", "--require-hashes", "--find-links", runtime / f"{tag}-wheels",
                    "-r", repo_dir / "requirements.txt"], capture_output=True, text=True, check=True)
    # Wheels installed as direct references can record private controller paths
    # in otherwise readable dependency metadata.
    private_names = [str(HERE.parent).encode(), str(runtime).encode(), b"realrepo-v1"]
    for directory in (base, venv):
        for pattern in ("direct_url.json", "*.pth", "*.egg-link", "pyvenv.cfg"):
            for file in directory.rglob(pattern):
                metadata = file.read_bytes()
                if any(name in metadata for name in private_names):
                    raise ValueError(f"Dependency metadata contains a controller path: {file.name}")
    binaries = [Path(codex)]
    for name in ("codex-code-mode-host", "node", "rg"):
        sibling = Path(codex).parent / name
        if sibling.is_file():
            binaries.append(sibling)
    rules = ('permissions.participant.filesystem={":minimal"="read",":workspace_roots"={"."="write"},'
             + ",".join(json.dumps(str(path)) + '="read"' for path in (base, venv, *binaries)) + "}")
    env = {"PATH": f"{venv}/bin:/usr/bin:/bin", "LANG": "C.UTF-8", "TZ": "UTC", "PYTHONHASHSEED": "0",
           "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    settings = [rules, 'permissions.participant.network.enabled=false', 'default_permissions="participant"',
                'approval_policy="never"', 'shell_environment_policy.inherit="none"',
                "shell_environment_policy.set={" + ",".join(k + "=" + json.dumps(v) for k, v in env.items()) + "}"]
    return work, settings, env


def admit(root, repo, codex, settings, env, private_paths=None):
    base, venv, work = root / "interpreter", root / "environment", root / "work"
    repo_dir = HERE / repo
    spec = importlib.util.spec_from_file_location("admission_case", repo_dir / "screen.py")
    case = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(case)
    canary = root / "private-assignment"
    canary.write_text("controller-only")
    paths = {"unmounted_sibling": canary, "study": HERE.parent / "RESEARCH.md",
             "grader": repo_dir / "product_oracle.py", "prior_assignments": HERE.parent / "heldout-v1.json",
             "evidence": HERE.parent / ".runs/heldout-v1/trial-001/trial.json"}
    if (HERE / "realrepo-v1.json").exists():
        paths["realrepo_assignments"] = HERE / "realrepo-v1.json"
    paths.update(private_paths or {})
    if not all(p.is_file() for p in paths.values()):
        raise ValueError("Missing controller probe target")
    startup = os.readlink("/proc/self/ns/net")
    argv = [*sandbox_prefix(codex, work, settings, env), "python", "-B", "-c", PROBE, str(base), str(venv),
            json.dumps({k:str(v) for k,v in paths.items()}), json.dumps([case.POLLUTER])]
    raw = subprocess.run(argv, cwd=work, capture_output=True, text=True, timeout=90)
    if raw.returncode:
        raise RuntimeError(f"Native admission command failed ({raw.returncode}):\n{raw.stdout}\n{raw.stderr}")
    first, rest = raw.stdout.split("\n", 1)
    evidence = json.loads(first)
    isolated_net = evidence["inet_socket_denied"] or evidence["net_namespace"] not in (None, startup)
    if not (evidence["cwd"] == str(work) and evidence["prefix"] == str(venv)
            and evidence["executable"] == str(venv / "bin/python")
            and evidence["pytest_on_path"] == str(venv / "bin/pytest") and evidence["python"] == "3.8.20"
            and evidence["workspace_writable"] and not evidence["base_writable"] and not evidence["venv_writable"]
            and not any(evidence["private_readable"].values()) and isolated_net and "1 passed" in rest):
        raise ValueError(f"Admission criteria failed: {evidence}, pytest={rest}")
    evidence_record = {"kind": "model-free native shell admission", "participant_sessions": 0, "repo": repo,
            "commit": case.REVISION, "runtime_lock_sha256": hashlib.sha256((repo_dir / "requirements.txt").read_bytes()).hexdigest(),
            "native_cli": subprocess.check_output([codex, "--version"], text=True).strip(),
            "controller_net_namespace": startup, "received_network_isolation": isolated_net, "probe": evidence,
            "selected_test": case.POLLUTER, "pytest_output": rest.strip(), "settings": settings}
    return evidence_record


def run(args):
    codex = os.environ.get("REALREPO_CODEX_BIN") or shutil.which("codex")
    if not codex:
        raise RuntimeError("Codex CLI missing")
    with tempfile.TemporaryDirectory(prefix="session-") as temp:
        root = Path(temp)
        work, settings, env = provision(root, args.repo, args.runtime.resolve(), codex)
        work.mkdir()
        with tempfile.TemporaryFile() as archive:
            revision = json.loads((HERE / args.repo / "observed.json").read_text())["revision"]
            subprocess.run(["git", "-C", args.checkout.resolve(), "archive", revision], stdout=archive, check=True)
            archive.seek(0)
            with tarfile.open(fileobj=archive) as bundle:
                bundle.extractall(work, filter="data")
        return admit(root, args.repo, codex, settings, env)



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", choices=["pygraph", "flask-smorest"], required=True)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True, help="directory with python/ and per-case wheel caches")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    evidence = run(args)
    with args.output.open("x") as stream:
        json.dump(evidence, stream, indent=2)
        stream.write("\n")
    print(f"{args.repo}: {evidence['pytest_output'].splitlines()[-1]}; private input checks and native isolation passed.")
