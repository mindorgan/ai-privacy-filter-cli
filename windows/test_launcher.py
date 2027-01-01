"""Portable checks for the embedded Python in the Windows launch scripts.

These tests do not emulate the WSL2 kernel or PowerShell itself.
"""
import ast
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HERE = Path(__file__).resolve().parent


def python_body(name):
    text = (HERE / name).read_text(encoding="utf-8")
    return text.split("$code = @'\n", 1)[1].split("\n'@", 1)[0]


class LauncherTests(unittest.TestCase):
    def test_embedded_python_compiles(self):
        for filename in ("install.ps1", "run.ps1"):
            compile(python_body(filename), filename, "exec")

    def test_live_interop_rejects_late_registration(self):
        tree = ast.parse(python_body("install.ps1"))
        body = [node for node in tree.body if
                isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id == "interop_error"
                or isinstance(node, ast.FunctionDef) and node.name == "validate_live_interop"]
        scope = {"Path": Path, "sys": sys}
        exec(compile(ast.Module(body=body, type_ignores=[]), "install.ps1", "exec"), scope)
        with tempfile.TemporaryDirectory() as tmp:
            registry = Path(tmp)
            (registry/"WSLInterop").write_text("disabled\ninterpreter /init\n")
            scope["validate_live_interop"](registry, None)
            late = registry/"WSLInterop-late"
            late.write_text("enabled\ninterpreter /init\n")
            with self.assertRaises(SystemExit):
                scope["validate_live_interop"](registry, None)
            late.write_text("disabled\n")
            scope["validate_live_interop"](registry, None)
            late.write_text("")
            with self.assertRaises(SystemExit):
                scope["validate_live_interop"](registry, None)

    def test_source_whitelist_excludes_private_data(self):
        tree = ast.parse(python_body("install.ps1"))
        whitelist = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
                name = node.targets[0].id
                if name in ("required", "optional"):
                    whitelist[name] = ast.literal_eval(node.value)
        self.assertEqual(set(whitelist), {"required", "optional"})
        for source in whitelist["required"] | whitelist["optional"]:
            self.assertFalse(Path(source).is_absolute())
            self.assertNotIn("..", Path(source).parts)
            self.assertNotIn("desktop", source)
            self.assertNotIn("web-filter", source)
            self.assertFalse(source.endswith((".pem", ".key", ".jsonl")))
            self.assertFalse(source.startswith(("logs", "runtime", "vendor")))
        for source in whitelist["required"]:
            self.assertTrue((HERE.parent / source).is_file(), source)

    @unittest.skipUnless(hasattr(os, "geteuid") and os.geteuid() != 0,
                         "actual launcher refuses root and requires POSIX paths")
    def test_argument_and_cwd_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            root = home / ".local/share/ai-privacy-filter"
            root.mkdir(parents=True)
            (root / "scripts").mkdir()
            (root / "scripts/filter_cli.py").write_text(
                "import json,os,sys; print(json.dumps([sys.argv[1:],os.getcwd()]))"
            )
            cwd = home / "project with spaces"
            cwd.mkdir()
            args = ["--resume", "", 'quoted "text"', "한글", "; echo not-a-command"]
            payload = {"action": "run", "provider": "claude",
                       "cwd": "~/project with spaces", "arguments": args}
            encode = lambda x: base64.b64encode(x.encode()).decode()
            result = subprocess.run(
                [sys.executable, "-c",
                 "import base64,sys;exec(base64.b64decode(sys.argv.pop(1)))",
                 encode(python_body("run.ps1")), encode(json.dumps(payload))],
                env={**os.environ, "HOME": tmp}, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout),
                             [["run", "claude", *args], str(cwd.resolve())])


if __name__ == "__main__":
    unittest.main()
