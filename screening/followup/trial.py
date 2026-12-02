"""Rehearse or collect the frozen follow-up in neutral native participant shells."""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from release import BIN, CASES, HERE, PLAN, ROOT, RUNTIME, SERIES, file_hash, load, save, stage, tree_hash, verify
import realrepo_admission as admission
from realrepo_session import capture
from live_slot import DISABLED, now
from grade import grade

SMOKE = """
import hashlib, json, pathlib, sys
digest = hashlib.sha256(sys.stdin.buffer.read()).hexdigest()
print(json.dumps(dict(type="scripted.received", sha256=digest)))
path = pathlib.Path(sys.argv[1])
before, after = sys.argv[2:4]
source = path.read_text()
assert source.count(before) == 1
path.write_text(source.replace(before, after))
print(json.dumps(dict(type="turn.completed")))
"""


def one(slot, release, dest, cli, scripted):
    repo = slot["repo"]
    with tempfile.TemporaryDirectory(prefix="session-") as scratch:
        root = Path(scratch)
        work, settings, env = admission.provision(root, "pygraph", RUNTIME, str(cli))
        temp = root/"scratch"
        temp.mkdir()
        # The historical tests use temporary directories. Give each session a
        # private HOME and TMPDIR outside its recovered source tree.
        env.update(HOME=str(temp),TMPDIR=str(temp))
        settings[0] = settings[0][:-1] + "," + json.dumps(str(temp)) + '="write"}'
        settings[-1] = "shell_environment_policy.set={" + ",".join(k+"="+json.dumps(v) for k,v in env.items())+"}"
        staged = root/"stage"
        staged.mkdir()
        stage(slot,staged,release)
        shutil.copytree(staged/"workspace",work,symlinks=True)
        private = dict(manifest=PLAN,protocol=HERE/"PROTOCOL.md",prompt=staged/"prompt.txt",
                       grader=HERE/"product_checks.py",evidence=staged/"evidence.json")
        args = [*admission.sandbox_prefix(cli, work, settings, env),"python","-B","-c",admission.PROBE,
                root/"interpreter",root/"environment",json.dumps({k:str(v) for k,v in private.items()}),
                json.dumps([CASES[repo][1]])]
        probe = subprocess.run(args,cwd=work,text=True,capture_output=True,timeout=90)
        if probe.returncode:
            raise RuntimeError(f"Admission failed before delivery: {probe.stdout} {probe.stderr}")
        first, rest = probe.stdout.split("\n",1)
        checks = json.loads(first)
        if (any(checks["private_readable"].values()) or not checks["workspace_writable"] or
            checks["base_writable"] or checks["venv_writable"] or checks["python"] != release["python"] or
            checks["pytest"] != release["runtime"]["pytest"] or "1 passed" not in rest or
            not (checks["inet_socket_denied"] or checks["net_namespace"] not in (None,os.readlink("/proc/self/ns/net")))):
            raise ValueError(f"Participant shell failed admission: {checks}")
        if tree_hash(work) != release["starter_sha256"][repo][slot["variant"]]:
            raise ValueError("Admission changed starter")
        settings += ['model_reasoning_effort="medium"','web_search="disabled"','project_doc_max_bytes=0']
        host = {k:os.environ[k] for k in ("HOME","USER","LOGNAME","LANG","XDG_RUNTIME_DIR") if k in os.environ}
        host["PATH"] = os.defpath
        state = dict(scripted=scripted,exposed=False,prompt_submitted=False,session_status="preflight_error",usage=None)
        if scripted:
            edit = (["mdutils/mdutils.py","        self.read_md_file(self.file_name)\n",""] if repo=="mdutils" else
                    ["configbetter/__init__.py","        else:\n            import tempfile\n            self.__cache = tempfile.mkdtemp()\n",""])
            command = [*admission.sandbox_prefix(cli,work,settings,env),"python","-B","-c",SMOKE,*edit]
        else:
            catalog = load(Path.home()/".codex/models_cache.json")
            model = next(m for m in catalog["models"] if m["slug"] == release["model"])
            import hashlib
            state["local_model_messages_sha256"] = hashlib.sha256(json.dumps(model["model_messages"],sort_keys=True).encode()).hexdigest()
            command = [cli,"--no-daemon","-a","never","exec","--ephemeral","--ignore-user-config","--ignore-rules",
                       "--skip-git-repo-check","--strict-config","--color","never","--json","--model",release["model"],
                       "-C",str(work),*(x for s in settings for x in ("-c",s)),
                       *(x for feature in DISABLED for x in ("--disable",feature)),"--enable","skip_host_skill_discovery","-"]
        # Exclusive publication of an assignment precedes any possible delivery.
        dest.mkdir(parents=True,exist_ok=False)
        for child in staged.iterdir():
            shutil.move(child,dest/child.name)
        save(dest/"admission.json",checks)
        save(dest/"command.json",list(map(str,command)))
        save(dest/"assignment.json",dict(phase="rehearsal" if scripted else "primary",slot=slot,
                                        manifest_sha256=file_hash(PLAN),created_utc=now(),runtime_directory=str(root)))
        try:
            capture(command,work,dest,state,(dest/"prompt.txt").read_bytes(),host,scripted,release)
        except Exception as exc:
            state.update(session_status="infrastructure_error",error=str(exc))
        finally:
            if state["prompt_submitted"]:
                shutil.copytree(work,dest/".returned.partial",symlinks=True)
                (dest/".returned.partial").rename(dest/"returned")
            save(dest/"session-stop.json",state)
        result = grade(dest,repo,dest/"grade",cli)
        save(dest/"grade.json",result)
        print(f"{dest.name} {repo} {state['session_status']} product={result['status']}",flush=True)
        if scripted and (state["session_status"]!="completed" or result["status"]!="pass" or
                         tree_hash(work)==release["starter_sha256"][repo]["seeded"]):
            raise ValueError("Scripted delivery, recovery or grade failed")
        return state


def run(action, rehearsal):
    release = verify()
    with tempfile.TemporaryDirectory(prefix="tools-") as tmp:
        for name,expected in release["binary_sha256"].items():
            dest = Path(tmp)/name
            shutil.copy2(BIN/name,dest)
            if file_hash(dest)!=expected:
                raise ValueError("Binary fingerprint mismatch")
        cli = Path(tmp)/"codex"
        if subprocess.check_output([cli,"--version"],text=True).strip()!="codex-cli "+release["cli"]:
            raise ValueError("Wrong CLI")
        if action=="rehearse":
            rehearsal.mkdir(parents=True,exist_ok=False)
            for repo in CASES:
                slot = next(s for s in release["slots"] if s["repo"]==repo and s["variant"]=="seeded")
                one(slot,release,rehearsal/repo,cli,True)
            save(rehearsal/"verified.json",dict(manifest_sha256=file_hash(PLAN),repositories=list(CASES)))
            return
        if load(rehearsal/"verified.json") != dict(manifest_sha256=file_hash(PLAN),repositories=list(CASES)):
            raise ValueError("Rehearsal does not match this release")
        for slot in release["slots"]:
            dest = SERIES / f"slot-{slot['slot']:03d}"
            if dest.exists():
                a = load(dest/"assignment.json")
                if a["phase"]!="primary" or a["slot"]!=slot or a["manifest_sha256"]!=file_hash(PLAN):
                    raise ValueError("Existing primary assignment mismatch")
                load(dest/"session-stop.json")
                load(dest/"grade.json")
                continue
            state = one(slot,release,dest,cli,False)
            if state["session_status"]=="infrastructure_error" or state["exposed"] is not True:
                raise RuntimeError("Primary attempt retained. Diagnose delivery before continuing.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("rehearse","collect"))
    parser.add_argument("--rehearsal",type=Path,default=ROOT/".runs/realrepo-v2-rehearsal")
    args = parser.parse_args()
    run(args.action,args.rehearsal.resolve())
