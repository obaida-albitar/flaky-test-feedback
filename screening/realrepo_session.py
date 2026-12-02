"""Capture one frozen assignment or a labeled model-free rehearsal in its admitted shell."""
import hashlib
import json
import os
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import realrepo_admission as admission
import realrepo_plan as plan

sys.path.insert(0, str(plan.HERE.parent))
from live_slot import DISABLED, now

# The native smoke process acknowledges exactly what arrived over stdin and makes
# product, added-file and deleted-file changes for the outer recovery check.
SMOKE = r"""
import hashlib, json, sys
from pathlib import Path
prompt = sys.stdin.buffer.read()
receipt = hashlib.sha256(prompt).hexdigest()
print(json.dumps({"type":"scripted.received", "sha256":receipt}), flush=True)
target = Path("flask_smorest/pagination.py")
text = target.read_text()
seed = "    PAGINATION_ARGUMENTS_PARSER.DEFAULT_VALIDATION_STATUS = 400\n"
if text.count(seed) != 1:
    raise ValueError("Smoke rehearsal expects the seeded Flask checkout")
target.write_text(text.replace(seed, ""))
nested = Path("rehearsal-evidence/receipt.txt")
nested.parent.mkdir()
nested.write_text(receipt + "\n")
Path("AUTHORS.rst").unlink()
print(json.dumps({"type":"item.completed", "item":{"type":"file_change","id":"scripted-edit"}}))
print(json.dumps({"type":"turn.completed"}))
"""


def save(path, obj):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2) + "\n")
    tmp.replace(path)


def tree_hash(work):
    entries = []
    for path in sorted(work.rglob("*")):
        name = path.relative_to(work).as_posix()
        if path.is_symlink():
            entries.append([name, "symlink", os.readlink(path)])
        elif path.is_file():
            mode = "executable" if path.stat().st_mode & 0o111 else "file"
            entries.append([name, mode, plan.digest(path.read_bytes())])
    return plan.digest(json.dumps(entries, ensure_ascii=True, separators=(",", ":")).encode())


def capture(command, work, trial, state, prompt, env, scripted, release):
    events = queue.Queue()
    items = set()
    receipt = False
    complete = False
    started = time.monotonic()
    with (trial / "agent-log.jsonl").open("x") as log, (trial / "cli-stderr.txt").open("x") as err:
        def record(event):
            log.write(json.dumps({"utc": now(), "event": event}) + "\n")
            log.flush()

        with subprocess.Popen(command, cwd=work, env=env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=err, start_new_session=True) as child:
            def reader():
                try:
                    for line in child.stdout:
                        events.put(line)
                finally:
                    events.put(None)
            threading.Thread(target=reader, daemon=True).start()
            state.update(started_utc=now(), pid=child.pid, session_status="infrastructure_error")
            try:
                child.stdin.write(prompt)
                child.stdin.close()
                state["prompt_submitted"] = True
                state["exposed"] = False if scripted else None
                record({"type": "controller.submitted", "prompt_sha256": plan.digest(prompt)})
                while True:
                    remaining = started + release["seconds"] - time.monotonic()
                    if remaining <= 0:
                        raise queue.Empty
                    line = events.get(timeout=remaining)
                    if line is None:
                        break
                    try:
                        event = json.loads(line)
                    except (ValueError, UnicodeError):
                        record({"type": "controller.invalid_event", "raw": line.decode(errors="replace")})
                        raise ValueError("Malformed participant event")
                    record(event)
                    item = event.get("item", {})
                    kind = item.get("type")
                    if not scripted and kind in ("command_execution", "file_change", "agent_message", "reasoning"):
                        state["exposed"] = True
                    if kind and kind not in ("agent_message", "reasoning", "error"):
                        items.add(item["id"])
                    if event.get("type") == "scripted.received":
                        receipt = event.get("sha256") == plan.digest(prompt)
                    if event.get("type") == "turn.completed":
                        complete = True
                        state["usage"] = event.get("usage")
                    if len(items) >= release["tool_items"]:
                        state["session_status"] = "timeout"
                        break
                if state["session_status"] != "timeout":
                    child.wait(timeout=max(.01, started + release["seconds"] - time.monotonic()))
                    if complete and child.returncode == 0 and (receipt if scripted else state["exposed"] is True):
                        state["session_status"] = "completed"
            except (queue.Empty, subprocess.TimeoutExpired):
                state["session_status"] = "timeout"
            finally:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait()
                state.update(observable_tool_items=len(items), elapsed_seconds=round(time.monotonic()-started, 4),
                             stopped_utc=now(), exit_code=child.returncode)
                record({"type": "controller.stop", "status": state["session_status"], "exit_code": child.returncode})


def run_session(trial: Path, repo: str, runtime: Path, scripted: bool):
    trial = trial.resolve()
    release = plan.verify()
    evidence = json.loads((trial / "evidence.json").read_text())
    slot = evidence["assignment"]
    if (slot not in release["slots"] or slot["repo"] != repo
            or evidence["manifest_sha256"] != plan.digest(plan.PLAN.read_bytes())):
        raise ValueError("Staged evidence disagrees with frozen assignment")
    prompt = (trial / "prompt.txt").read_bytes()
    expected_tree = release["starter_sha256"][repo][slot["variant"]]
    if plan.digest(prompt) != slot["prompt_sha256"] or tree_hash(trial / "workspace") != expected_tree:
        raise ValueError("Staged checkout or prompt changed since preparation")
    codex = os.environ.get("REALREPO_CODEX_BIN") or shutil.which("codex")
    if not codex:
        raise ValueError("Codex CLI unavailable")
    host = {k:os.environ[k] for k in ("HOME", "USER", "LOGNAME", "LANG", "XDG_RUNTIME_DIR") if k in os.environ}
    host["PATH"] = os.defpath
    version = subprocess.check_output([codex, "--version"], env=host, text=True).strip()
    if not scripted and version != "codex-cli " + release["cli"]:
        raise ValueError(f"Expected codex-cli {release['cli']}; available: {version}")
    state = dict(session_status="preflight_error", exposed=False, prompt_submitted=False, usage=None,
                 elapsed_seconds=None, snapshot_recovered=False, scripted=scripted, cli_version=version)
    # Exclusive claim precedes any possible prompt delivery. Keep its location
    # even if the controller dies before it can collect the participant tree.
    with (trial / "session-start.json").open("x") as claim:
        root = Path(tempfile.mkdtemp(prefix="session-"))
        json.dump({"created_utc":now(), "runtime_directory":str(root), "scripted":scripted}, claim)
    work = root / "work"
    admitted = False
    try:
        work, settings, shell_env = admission.provision(root, repo, runtime.resolve(), codex)
        shutil.copytree(trial / "workspace", work, symlinks=True)
        checks = admission.admit(root, repo, codex, settings, shell_env,
                                 {"trial_evidence":trial/"evidence.json", "trial_prompt":trial/"prompt.txt"})
        save(trial / "admission.json", checks)
        if tree_hash(work) != expected_tree:
            raise ValueError("Checkout changed during admission")
        settings += ['model_reasoning_effort="medium"', 'web_search="disabled"', 'project_doc_max_bytes=0']
        if scripted:
            command = [*admission.sandbox_prefix(codex, work, settings, shell_env), "python", "-B", "-c", SMOKE]
        else:
            command = [codex, "--no-daemon", "-a", "never", "exec", "--ephemeral", "--ignore-user-config",
                       "--ignore-rules", "--skip-git-repo-check", "--strict-config", "--color", "never",
                       "--json", "--model", release["model"], "-C", str(work),
                       *(arg for setting in settings for arg in ("-c", setting)),
                       *(arg for feature in DISABLED for arg in ("--disable", feature)),
                       "--enable", "skip_host_skill_discovery", "-"]
            catalog = json.loads((Path.home()/".codex/models_cache.json").read_text())
            entry = next(e for e in catalog["models"] if e["slug"] == release["model"])
            state["local_model_messages_sha256"] = plan.digest(json.dumps(entry["model_messages"],sort_keys=True).encode())
            state["catalog_comp_hash"] = entry.get("comp_hash")
        with open(codex, "rb") as f:
            state["cli_sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
        save(trial/"command.json", command)
        admitted = True
        capture(command, work, trial, state, prompt, host, scripted, release)
    except Exception as exc:
        state["error"] = str(exc)
        state["session_status"] = "infrastructure_error" if admitted else "preflight_error"
    finally:
        if admitted and state["prompt_submitted"]:
            try:
                # Publish only a complete snapshot; preserve the native work path on any failure.
                partial = trial / ".returned.partial"
                shutil.copytree(work, partial, symlinks=True)
                partial.rename(trial / "returned")
                state["snapshot_recovered"] = True
            except OSError as exc:
                state.update(snapshot_error=str(exc), recovery_directory=str(root))
        save(trial / "session-stop.json", state)
        if "recovery_directory" not in state:
            shutil.rmtree(root)
    return state
