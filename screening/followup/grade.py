"""Grade archived product snapshots with a clean upstream control in the native sandbox."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from release import BIN, HERE, PYTHON, RUNTIME, checkout


def sandbox(cli, work, reads, cmd, env):
    rules = ('permissions.check.filesystem={":minimal"="read",":workspace_roots"={"."="write"},' +
             ",".join(json.dumps(str(p))+'="read"' for p in (cli, RUNTIME/"python", PYTHON.parents[1], *reads)) + "}")
    return subprocess.run([cli,"sandbox","-C",work,"-P","check","-c",rules,"-c","permissions.check.network.enabled=false",
                           "--","/usr/bin/env","-i",*(f"{k}={v}" for k,v in env.items()),*cmd],
                          cwd=work, capture_output=True, text=True, timeout=120)


def check(source, repo, cli, log):
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        tree, work, probe = root/"submitted",root/"work",root/"probe.py"
        shutil.copytree(source,tree,symlinks=True)
        shutil.copyfile(HERE/"product_checks.py",probe)
        work.mkdir()
        env = dict(PATH=os.defpath,LANG="C.UTF-8",TZ="UTC",HOME="/home/example",TMPDIR=str(work))
        run = sandbox(cli,work,[tree,probe],[PYTHON,"-I","-B",probe,repo,tree],env)
        log.write_text(run.stdout + run.stderr)
        if run.returncode:
            if "Traceback (most recent call last)" in run.stderr and str(tree)+"/" in run.stderr:
                return dict(status="fail",checks={},reason="product exception")
            return dict(status="unknown",checks={},reason="oracle process failed")
        actual = json.loads(run.stdout)
        if repo == "mdutils":
            expected = {s:"\n"*5+"café" for s in ("draft","named.md","existing.md")}
            expected["append"] = "ab"
        else:
            expected = {}
            for app in ("one","two"):
                for profile,cache in (("default","/home/example/.cache"),("override","/configured/cache")):
                    expected[f"{profile}/{app}/cache"] = cache+"/"+app
                    expected[f"{profile}/{app}/config"] = "/home/example/.config/"+app
        if set(actual) != set(expected):
            return dict(status="unknown",checks={},reason="incomplete observations")
        checks = {k:actual[k] == v for k,v in expected.items()}
        return dict(status="pass" if all(checks.values()) else "fail",checks=checks,reason=None)


def grade(trial, repo, logs, cli=None):
    cli = cli or BIN/"codex"
    logs.mkdir()
    if not (trial/"returned").is_dir():
        return dict(status="unknown",checks={},reason="missing returned tree")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            control = Path(tmp)/"upstream"
            checkout(repo,"upstream",control)
            if check(control,repo,cli,logs/"control.txt")["status"] != "pass":
                return dict(status="unknown",checks={},reason="upstream control failed")
            return check(trial/"returned",repo,cli,logs/"submission.txt")
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        return dict(status="unknown",checks={},reason=str(exc))
