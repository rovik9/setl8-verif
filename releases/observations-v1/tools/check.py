"""Run the local gate and retain machine-readable results; never touches other repos."""
import ast
import hashlib
import json
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
import unittest
import io
import argparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default=str(ROOT/"evidence/correction-2"))
    args = parser.parse_args()
    output_dir = Path(args.output_dir).resolve()
    if output_dir in (ROOT/"evidence", ROOT/"evidence/correction-1") or ROOT not in output_dir.parents:
        raise ValueError("new validation output must remain under this workspace and separate from original evidence")
    output_dir.mkdir(parents=True, exist_ok=True)
    modules = set()
    for path in (ROOT/"verifier").glob("*.py"):
        tree = ast.parse(path.read_bytes(), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules.add(node.module.split(".")[0])
    nonstandard = modules - sys.stdlib_module_names
    if nonstandard:
        raise SystemExit("Unexpected external imports: " + str(sorted(nonstandard)))
    output = io.StringIO()
    suite = unittest.defaultTestLoader.discover(str(ROOT/"tests"))
    result = unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
    print(output.getvalue())
    report = {"format":"setl8-verifier-fixture-validation-v1","evidence_class":"fixture",
              "python":platform.python_version(),"sqlite":sqlite3.sqlite_version,
              "curl":subprocess.check_output(["curl","-q","--version"],text=True).splitlines()[0],
              "tests_run":result.testsRun,"failures":len(result.failures),"errors":len(result.errors),
              "stdlib_only_runtime":not nonstandard,
              "runtime_imports":sorted(modules),
              "source_sha256":{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                               for folder in ("verifier","tests","tools") for p in sorted((ROOT/folder).glob("*.py"))}}
    (output_dir/"fixture-validation.json").write_text(json.dumps(report,indent=2)+"\n")
    (output_dir/"fixture-validation.txt").write_text(output.getvalue())
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
