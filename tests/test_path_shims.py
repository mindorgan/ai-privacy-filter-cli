import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from ai_privacy_filter import path_shims as shim


SOURCE = Path(__file__).resolve().parents[1]


class ShimTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="aipf-path-test-")
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home with spaces"
        self.home.mkdir()
        self.project = Path(self.tmp.name) / "project with ' quote"
        self.project.mkdir()
        self.bin = self.home / "bin"
        self.bin.mkdir()
        self.path = str(self.bin) + os.pathsep + os.environ.get("PATH", "")
        self.env = {**os.environ, "HOME": str(self.home), "PATH": self.path}
        self.env.pop(shim.SHIM_ENV, None)
        self.env.pop('AI_PRIVACY_FILTER_CROSS_PROVIDER', None)
        (self.project/"scripts").mkdir()
        self.launcher = self.project / "scripts/filter_cli.py"
        self.launcher.write_text("import json,os,sys; print(json.dumps({'args':sys.argv[1:],'cwd':os.getcwd(),'shim_dir':os.environ.get('AI_PRIVACY_FILTER_SHIM_DIR'),'path':os.environ.get('PATH'),'cross_provider':os.environ.get('AI_PRIVACY_FILTER_CROSS_PROVIDER')}))\n")
        for filename in ("scripts/path_shims.py", "enable-filter-path.sh", "disable-filter-path.sh"):
            shutil.copy2(SOURCE / filename, self.project / filename)
        shutil.copytree(SOURCE/"src",self.project/"src")
        for name in shim.COMMANDS.values():
            p = self.bin / name
            p.write_text("#!/bin/sh\nprintf 'ORIGINAL:%s\\n' \"$1\"\n")
            p.chmod(0o700)

    def test_zero_alias_dispatches_only_explicit_native_action(self):
        with patch.dict(os.environ,self.env,clear=True):
            path=shim.prepare(self.project)
            for alias,provider in (("claude0","claude"),("codex0","codex"),("agy0","antigravity"),("antigravity0","antigravity")):
                result=subprocess.check_output([str(path/alias),"--version"],env=self.env,text=True)
                self.assertEqual(json.loads(result)["args"],["native",provider,"--version"])
            self.assertIn(b"run claude", (path/"claude").read_bytes())

    def test_provider_resolution_skips_own_shims_and_old_wrappers(self):
        with patch.dict(os.environ, self.env, clear=True):
            path = shim.prepare(self.project)
            old = self.home / "old wrapper bin"
            old.mkdir()
            for name in shim.COMMANDS.values():
                p = old / name
                p.write_bytes(b"#!/bin/sh\n" + shim.MARKER + b"exit 1\n")
                p.chmod(0o700)
            os.environ["PATH"] = os.pathsep.join((str(path), str(old), str(self.bin)))
            for provider, name in shim.COMMANDS.items():
                self.assertEqual(shim.resolve_executable(provider, self.project), str((self.bin / name).resolve()))
            os.environ["PATH"] = str(path)
            for provider in shim.COMMANDS:
                with self.assertRaises(RuntimeError):
                    shim.resolve_executable(provider, self.project)

    def test_different_python_interpreters_share_project_without_conflict(self):
        with patch.dict(os.environ, self.env, clear=True):
            with patch.object(shim.sys, 'executable', '/usr/bin/python3'):
                system = shim.prepare(self.project)
            with patch.object(shim.sys, 'executable', '/opt/miniforge/bin/python3'):
                conda = shim.prepare(self.project)
            self.assertNotEqual(system, conda)
            self.assertIn(b'/usr/bin/python3', (system/'claude').read_bytes())
            self.assertIn(b'/opt/miniforge/bin/python3', (conda/'claude').read_bytes())
            os.environ['PATH'] = str(system) + os.pathsep + self.path
            self.assertEqual(shim.updated_path('prepend', str(conda)), str(conda) + os.pathsep + self.path)
            self.assertEqual(shim.updated_path('remove'), self.path)

    def test_installed_agy_preferred_vendor_fallback_on_mac(self):
        vendor = self.project / "vendor"
        vendor.mkdir()
        p = vendor / "agy"
        p.write_text("#!/bin/sh\nexit 0\n")
        p.chmod(0o700)
        with patch.dict(os.environ, self.env, clear=True), patch.object(shim.sys, "platform", "darwin"):
            path = shim.prepare(self.project)
            os.environ["PATH"] = os.pathsep.join((str(path), str(self.bin)))
            self.assertEqual(shim.resolve_executable("antigravity", self.project), str((self.bin / "agy").resolve()))
            (self.bin / "agy").unlink()
            installed = self.home / ".local/bin/agy"
            installed.parent.mkdir(parents=True)
            installed.write_text("#!/bin/sh\nexit 0\n")
            installed.chmod(0o700)
            self.assertEqual(shim.resolve_executable("antigravity", self.project), str(installed.resolve()))
            installed.unlink()
            self.assertEqual(shim.resolve_executable("antigravity", self.project), str(p.resolve()))

    def test_conflict_left_untouched(self):
        with patch.dict(os.environ, self.env, clear=True):
            path = shim.prepare(self.project)
            p = path / "codex"
            p.write_text("unrelated content\n")
            with self.assertRaisesRegex(RuntimeError, "Conflicting shim"):
                shim.prepare(self.project)
            self.assertEqual(p.read_text(), "unrelated content\n")

    def test_symlink_conflict_refused(self):
        with patch.dict(os.environ, self.env, clear=True):
            path = shim.prepare(self.project)
            p = path / "claude"
            p.unlink()
            p.symlink_to(self.bin / "claude")
            with self.assertRaisesRegex(RuntimeError, "Conflicting shim"):
                shim.prepare(self.project)
            self.assertTrue(p.is_symlink())

    def test_path_preserves_empty_and_unrelated_entries(self):
        with patch.dict(os.environ, self.env, clear=True):
            path = shim.prepare(self.project)
            second = self.project.parent / "different installation"
            second.mkdir()
            (second / "scripts").mkdir()
            (second / "scripts/filter_cli.py").write_text("pass")
            other = shim.prepare(second)
            original = f":{self.bin}::/usr/bin:"
            os.environ["PATH"] = str(path) + ":" + original + ":" + str(other)
            self.assertEqual(shim.updated_path("prepend", str(path)), str(path) + ":" + original)
            self.assertEqual(shim.updated_path("remove"), original)

    def test_bash_and_zsh_enable_disable(self):
        script = r'''
set -e
source "$1/enable-filter-path.sh" --isolated >/dev/null
source "$1/enable-filter-path.sh" --isolated >/dev/null
case "$PATH" in "$AI_PRIVACY_FILTER_SHIM_DIR":*) ;; *) exit 10;; esac
for cmd in claude codex agy; do
    "$cmd" 'with space' '' 'a; $b' '한글'
done
# Inherited scripts also use the shim.
/bin/sh -c 'claude nested'
PATH="/unrelated/new-entry:$PATH"
source "$1/disable-filter-path.sh" -- >/dev/null
[ -z "${AI_PRIVACY_FILTER_SHIM_DIR:-}" ]
printf '%s\n' "$PATH"
claude unfiltered
'''
        for shell in ("bash", "zsh"):
            with self.subTest(shell=shell):
                executable = shutil.which(shell)
                if not executable:
                    continue
                result = subprocess.run([executable, "-f" if shell == "zsh" else "--noprofile", "-c", script, "test", str(self.project)],
                                        env=self.env, cwd=self.home, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                lines = result.stdout.splitlines()
                for n, provider in enumerate(("claude", "codex", "antigravity")):
                    record = json.loads(lines[n])
                    self.assertEqual(record["args"], ["run", provider, "with space", "", "a; $b", "한글"])
                    self.assertEqual(Path(record["cwd"]).resolve(), self.home.resolve())
                self.assertEqual(json.loads(lines[3])["args"], ["run", "claude", "nested"])
                self.assertEqual(lines[4], "/unrelated/new-entry:" + self.path)
                self.assertEqual(lines[5], "ORIGINAL:unfiltered")

    def test_zsh_to_bash_inherits_shims_and_preserves_profiles(self):
        zsh, bash = shutil.which("zsh"), shutil.which("bash")
        if not zsh or not bash:
            self.skipTest("both Bash and Zsh required")
        # A real user's profile is never read or rewritten by the shim utility.
        profiles = {self.home / name: "# profile must remain unchanged\n"
                    for name in (".zshrc", ".zprofile", ".bashrc", ".bash_profile")}
        for file, content in profiles.items():
            file.write_text(content)
        env = dict(self.env)
        env["ZDOTDIR"] = str(self.home)
        env.pop("BASH_ENV", None)
        script = r"""
set -e
source "$1/enable-filter-path.sh" --cross-provider >/dev/null
"$2" --noprofile --norc -c '
set -e
case "$PATH" in "$AI_PRIVACY_FILTER_SHIM_DIR":*) ;; *) exit 21;; esac
[ "$AI_PRIVACY_FILTER_CROSS_PROVIDER" = 1 ]
for cmd in claude codex agy; do
    "$cmd" "nested bash" "" "arg; \$HOME" "한글"
done
'
"""
        result = subprocess.run([zsh, "-f", "-c", script, "test",
                                 str(self.project), bash], env=env, cwd=self.home,
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        records = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(records), 3)
        expected_shim = (self.home.resolve() / ".local/share/ai-privacy-filter/shims")
        for record, provider in zip(records, ("claude", "codex", "antigravity")):
            self.assertEqual(record["args"], ["run", provider, "nested bash", "", "arg; $HOME", "한글"])
            self.assertEqual(Path(record["cwd"]).resolve(), self.home.resolve())
            self.assertEqual(Path(record["shim_dir"]).parent, expected_shim)
            self.assertEqual(record["path"], record["shim_dir"] + os.pathsep + self.path)
            self.assertEqual(record["cross_provider"], "1")
        for file, content in profiles.items():
            self.assertEqual(file.read_text(), content)

    def test_cross_provider_flags_and_failure_are_transactional(self):
        script = r"""
set -e
project=$1
set --
original=$PATH
export AI_PRIVACY_FILTER_CROSS_PROVIDER=previous
if source "$project/enable-filter-path.sh" --unknown; then exit 30; fi
[ "$PATH" = "$original" ]
[ "$AI_PRIVACY_FILTER_CROSS_PROVIDER" = previous ]
if source "$project/enable-filter-path.sh" --cross-provider --isolated; then exit 31; fi
[ "$AI_PRIVACY_FILTER_CROSS_PROVIDER" = previous ]
source "$project/enable-filter-path.sh" --cross-provider >/dev/null
[ "$AI_PRIVACY_FILTER_CROSS_PROVIDER" = 1 ]
protected_path=$PATH
protected_dir=$AI_PRIVACY_FILTER_SHIM_DIR
claude() { printf 'bypassed\n'; }
if source "$project/enable-filter-path.sh"; then exit 32; fi
[ "$PATH" = "$protected_path" ]
[ "$AI_PRIVACY_FILTER_SHIM_DIR" = "$protected_dir" ]
[ "$AI_PRIVACY_FILTER_CROSS_PROVIDER" = 1 ]
unset -f claude
if source "$project/disable-filter-path.sh" --unknown; then exit 33; fi
[ "$PATH" = "$protected_path" ]
[ "$AI_PRIVACY_FILTER_CROSS_PROVIDER" = 1 ]
source "$project/enable-filter-path.sh" >/dev/null
[ -z "${AI_PRIVACY_FILTER_CROSS_PROVIDER+x}" ]
claude default
source "$project/enable-filter-path.sh" --cross-provider >/dev/null
[ "$AI_PRIVACY_FILTER_CROSS_PROVIDER" = 1 ]
source "$project/disable-filter-path.sh" >/dev/null
[ -z "${AI_PRIVACY_FILTER_CROSS_PROVIDER+x}" ]
[ -z "${AI_PRIVACY_FILTER_SHIM_DIR+x}" ]
[ "$PATH" = "$original" ]
claude unfiltered
"""
        for shell in ("bash", "zsh"):
            with self.subTest(shell=shell):
                executable = shutil.which(shell)
                if not executable:
                    continue
                result = subprocess.run([executable, "-f" if shell == "zsh" else "--noprofile",
                                         "-c", script, "test", str(self.project)],
                                        env=self.env, cwd=self.home, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
                self.assertIn("Cross-provider opt-in", result.stderr)
                self.assertIn("Refusing partial PATH activation", result.stderr)
                lines = result.stdout.splitlines()
                self.assertEqual(json.loads(lines[0])["args"], ["run", "claude", "default"])
                self.assertIsNone(json.loads(lines[0])["cross_provider"])
                self.assertEqual(lines[1], "ORIGINAL:unfiltered")

    def test_quiet_activation_keeps_errors_and_cross_provider_scope(self):
        for shell in ("bash", "zsh"):
            executable = shutil.which(shell)
            if not executable:
                continue
            script = r"""
set -e
project=$1
source "$project/enable-filter-path.sh" --cross-provider --quiet
[ "$AI_PRIVACY_FILTER_CROSS_PROVIDER" = 1 ]
for cmd in claude codex agy; do
    [ "$(command -v "$cmd")" = "$AI_PRIVACY_FILTER_SHIM_DIR/$cmd" ]
done
"""
            result = subprocess.run([executable, "-c", script, "test", str(self.project)],
                                    env=self.env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertEqual(result.stdout, "")
            self.assertEqual(result.stderr, "")
            failure = script + r"""
claude() { :; }
if source "$project/enable-filter-path.sh" --quiet --cross-provider; then exit 31; fi
"""
            result = subprocess.run([executable, "-c", failure, "test", str(self.project)],
                                    env=self.env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertIn("Refusing partial PATH activation", result.stderr)

    def test_alias_or_function_shadowing_fails_closed(self):
        for shell in ("bash", "zsh"):
            executable = shutil.which(shell)
            if not executable:
                continue
            script = r'''
claude() { printf 'bypassed\n'; }
if source "$1/enable-filter-path.sh" --isolated; then exit 12; fi
[ -z "${AI_PRIVACY_FILTER_SHIM_DIR:-}" ] || exit 13
printf '%s\n' "$PATH"
'''
            result = subprocess.run([executable, "-c", script, "test", str(self.project)],
                                    env=self.env, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertIn("Refusing partial PATH activation", result.stderr)
            self.assertEqual(result.stdout.strip(), self.path)

    def test_direct_execution_does_not_enable_or_create_files(self):
        for shell in ("bash", "zsh"):
            executable = shutil.which(shell)
            if not executable:
                continue
            result = subprocess.run([executable, str(self.project / "enable-filter-path.sh")],
                                    env=self.env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stderr)
        self.assertFalse((self.home / ".local/share/ai-privacy-filter").exists())


if __name__ == "__main__":
    unittest.main()
