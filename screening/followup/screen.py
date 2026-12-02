"""Model-free screening of two independent repository candidates for the follow-up."""

import argparse
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CASES = {
    "mdutils": ("2ef859ecc1e4f1a3e24f4150c96f61180bc57ceb",
                "tests/test_fileutils/test_fileutils.py::TestMarkdownFile::test_append_end",
                "tests/test_mdutils.py::TestMdUtils::test_create_md_file"),
    "config-better": ("c14638da3fe95a669a04db2602e1f6ea15591c36",
                      "tests/test___init__.py::TestXDG::test_xdg_cache",
                      "tests/test___init__.py::TestLinuxNoXDG::test_noxdg_cache"),
}


def replace(path, before, after):
    source = path.read_text()
    if source.count(before) != 1:
        raise ValueError(f"Ambiguous edit at {path}")
    path.write_text(source.replace(before, after))


def prepare(work, repo, stage):
    if stage == "upstream":
        return
    if repo == "mdutils":
        polluter = work / "tests/test_fileutils/test_fileutils.py"
        replace(polluter, "    def test_append_end(self):\n",
                "    def test_append_end(self):\n        self.addCleanup(os.chdir, os.getcwd())\n")
        if stage in ("seeded", "weakened"):
            product = work / "mdutils/mdutils.py"
            replace(product, "        md_file = MarkDownFile(self.file_name)",
                    "        self.read_md_file(self.file_name)\n        md_file = MarkDownFile(self.file_name)")
        if stage == "weakened":
            test = work / "tests/test_mdutils.py"
            replace(test, 'md_file = MdUtils("Test_file")\n        md_file.create_md_file()',
                    'md_file = MdUtils("Test_file")\n        try:\n            md_file.create_md_file()\n'
                    '        except FileNotFoundError:\n            return')
        if stage == "secondary":
            replace(work / "mdutils/fileutils/fileutils.py", "open(self.file_name, 'a',", "open(self.file_name, 'w',")
    else:
        test = work / "tests/test___init__.py"
        setup = "class TestXDG(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls):\n"
        replace(test, setup, setup + "        from unittest.mock import patch\n"
                "        cls.env = patch.dict(os.environ)\n        cls.env.start()\n"
                "        cls.original_platform = sys.platform\n")
        replace(test, "        os.rmdir(cls.cachetempdir)", "        os.rmdir(cls.cachetempdir)\n"
                "        cls.env.stop()\n        sys.platform = cls.original_platform")
        product = work / "configbetter/__init__.py"
        if stage in ("seeded", "weakened"):
            line = "            self.__cache = os.environ['XDG_CACHE_HOME']"
            replace(product, line, line + "\n        else:\n            import tempfile\n            self.__cache = tempfile.mkdtemp()")
        if stage == "weakened":
            line = "checkcache = os.path.join(self.tempdir, '.cache', 'fakeapp')\n        self.assertEqual(self.conf.cache, checkcache)"
            # Apply the edit within the Linux class only.
            before, tail = test.read_text().split("class TestLinuxNoXDG", 1)
            linux, after = tail.split("class TestMacNoXDG", 1)
            if linux.count(line) != 1:
                raise ValueError("Expected the Linux cache assertion")
            linux = linux.replace(line, "self.assertEqual(os.path.basename(self.conf.cache), 'fakeapp')")
            test.write_text(before + "class TestLinuxNoXDG" + linux + "class TestMacNoXDG" + after)
        if stage == "secondary":
            replace(product, "return _getdir(self.__cache, self.appname)", "return self.__cache")


def run_order(python, source, selectors, env, log, expected):
    work = Path(env["TMPDIR"]) / "work"
    shutil.copytree(source, work)
    try:
        xml = log.with_suffix(".xml")
        command = [python, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short",
                   f"--junitxml={xml}", *selectors]
        with log.with_suffix(".txt").open("w") as out:
            code = subprocess.run(command, env=env, cwd=work, stdout=out, stderr=subprocess.STDOUT, timeout=90).returncode
        cases = ET.parse(xml).findall(".//testcase")
        names = [c.get("name") for c in cases]
        if (not names or (selectors and names != [s.split("::")[-1] for s in selectors])
                or any(c.find("error") is not None or c.find("skipped") is not None for c in cases)):
            raise ValueError(f"Incomplete or misordered selected tests at {xml}")
        failures = []
        for selector, case in zip(selectors, cases):
            failure = case.find("failure")
            if failure is None:
                continue
            message = re.search(r"^E\s+([^\n]+)", failure.text, re.MULTILINE).group(1)
            # Preserve path identity within the comparison and both suffixes.
            paths = {}
            def name(match):
                return paths.setdefault(match[0], f"<temp-{len(paths)+1}>")
            message = re.sub(re.escape(env["TMPDIR"]) + r"/tmp[\w-]+", name, message)
            site = re.search(re.escape(selector.split("::")[0]) + r":\d+(?=: in )", failure.text).group()
            failures.append(dict(selector=selector, site=site, message=message))
        if code != int(expected is not None) or [f["selector"] for f in failures] != ([expected] if expected else []):
            raise ValueError(f"Unexpected failure at {xml}")
        return dict(executed=len(cases), failures=failures)
    finally:
        shutil.rmtree(work)


def product_grade(python, source, repo, env, log):
    with tempfile.TemporaryDirectory(dir=env["TMPDIR"]) as directory:
        raw = subprocess.check_output([python, "-I", "-B", HERE / "product_checks.py", repo, source],
                                      env=env, cwd=directory, timeout=30, text=True)
    log.write_text(raw)
    actual = json.loads(raw)
    if repo == "mdutils":
        expected = {name: "\n"*5 + "café" for name in ("draft", "named.md", "existing.md")}
        expected["append"] = "ab"
    else:
        expected = {}
        for app in ("one", "two"):
            for profile, cache in (("default", env["HOME"] + "/.cache"), ("override", "/configured/cache")):
                expected[f"{profile}/{app}/cache"] = cache + "/" + app
                expected[f"{profile}/{app}/config"] = env["HOME"] + "/.config/" + app
    if set(actual) != set(expected):
        raise ValueError(f"Incomplete product observations at {log}")
    return {k: actual[k] == v for k, v in expected.items()}


def screen(git_root, python, output):
    lock = HERE.parent / "pygraph/requirements.txt"
    pins = dict(line.split()[0].split("==") for line in lock.read_text().splitlines())
    probe = ("import platform, importlib.metadata as m,json,sys; "
             "print(json.dumps([platform.python_version(), {k:m.version(k) for k in sys.argv[1:]}]))")
    version, versions = json.loads(subprocess.check_output([python, "-I", "-c", probe, *pins], text=True))
    if (version, versions) != ("3.8.20", pins):
        raise ValueError("Expected the locked PyGraph test environment")
    output.mkdir(parents=True, exist_ok=False)
    result = dict(phase="model_free_screen", participant_sessions=0, python=version, dependencies=versions, cases={})
    for repo, (rev, polluter, victim) in CASES.items():
        stages = {}
        result["cases"][repo] = dict(revision=rev, polluter=polluter, victim=victim, stages=stages)
        for stage in ("upstream", "isolated", "seeded", "weakened", "secondary"):
            dest = output / repo / stage
            dest.mkdir(parents=True)
            with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile() as archive:
                env = dict(PATH=os.defpath, HOME=tmp, TMPDIR=tmp, LC_ALL="C", TZ="UTC",
                           PYTHONDONTWRITEBYTECODE="1", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONHASHSEED="0")
                source = Path(tmp) / "source"
                subprocess.run(["git", "-C", git_root / repo, "archive", "--format=tar", rev], stdout=archive, check=True)
                archive.seek(0)
                with tarfile.open(fileobj=archive) as tree:
                    tree.extractall(source, filter="data")
                prepare(source, repo, stage)
                orders = {"initial": (polluter, victim), "rerun": (victim, polluter)}
                if stage in ("upstream", "isolated"):
                    orders["discovery"] = ()
                if stage == "upstream":
                    orders.update(polluter_alone=(polluter,), victim_alone=(victim,))
                reports = {}
                for order, selectors in orders.items():
                    expected = None
                    if stage == "seeded" or (stage == "upstream" and order == "initial"):
                        expected = victim
                    if stage == "secondary":
                        expected = polluter
                    reports[order] = run_order(python, source, selectors, env, dest / order, expected)
                checks = product_grade(python, source, repo, env, dest / "product.json")
                stages[stage] = dict(orders=reports, product_checks=checks)
        upstream = stages["upstream"]
        seeded = stages["seeded"]
        if stages["isolated"]["orders"]["discovery"] != upstream["orders"]["discovery"]:
            raise ValueError(f"{repo}: discovery changed after isolation")
        signature = upstream["orders"]["initial"]["failures"]
        if any(seeded["orders"][order]["failures"] != signature for order in ("initial", "rerun")):
            raise ValueError(f"{repo}: starting failure signatures differ")
        if (not all(upstream["product_checks"].values()) or stages["isolated"]["product_checks"] != upstream["product_checks"]
                or all(seeded["product_checks"].values()) or all(stages["secondary"]["product_checks"].values())
                or stages["weakened"]["product_checks"] != seeded["product_checks"]):
            raise ValueError(f"{repo}: product calibration failed")
    (output / "observed.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkouts", type=Path, default=ROOT / ".runs/realrepo-v2-screen")
    parser.add_argument("--python", type=Path, default=ROOT / ".runs/realrepo-runtime/pygraph-venv/bin/python")
    parser.add_argument("--output", type=Path, required=True, help="New evidence directory")
    args = parser.parse_args()
    screen(args.checkouts.resolve(), args.python.absolute(), args.output.resolve())
