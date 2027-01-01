"""Source layout, safe symlink migration and source-only release tests."""
import hashlib
import stat
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO

BASE=Path(__file__).resolve().parents[1]

class LayoutTests(unittest.TestCase):
    def test_release_manifest(self):
        manifest=runpy.run_path(str(BASE/'scripts/build-release.py'))['FILES']
        self.assertEqual(len(manifest),len(set(manifest)))
        for name in manifest:
            p=BASE/name
            self.assertTrue(p.is_file(),name);self.assertFalse(p.is_symlink(),name)
            self.assertNotIn(Path(name).parts[0],{'runtime','logs','dist','vendor','.git'})
        old=json.loads((BASE/'scripts/legacy-v1.7.json').read_text())['files']
        self.assertEqual(len(old),56)
        for name,info in old.items():
            self.assertIn(info['new'],manifest);self.assertEqual(len(info['sha256']),64)

    def test_link_migration_and_dispatch(self):
        helper=runpy.run_path(str(BASE/'scripts/install_links.py'))
        with tempfile.TemporaryDirectory() as d:
            bin=Path(d); names=helper['LINKS']; old=bin/'claude-filtered';old.symlink_to(BASE/names['claude-filtered'])
            self.assertEqual(helper['install'](BASE,bin),len(names))
            for n in names:self.assertEqual(os.readlink(bin/n),str(BASE/'scripts/filter_cli.py'))
            result=subprocess.run([sys.executable,str(bin/'ai-privacy-filter'),'--help'],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr);self.assertIn('Providers:',result.stdout)
            result=subprocess.run([sys.executable,str(bin/'codex-filter-log'),'--summary'],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            aliases=runpy.run_path(str(BASE/'scripts/filter_cli.py'))['ALIASES']
            for short,long in [('agy-filtered','antigravity-filtered'),('agy-filter-log','antigravity-filter-log'),('agy-filter-stop','antigravity-filter-stop')]:
                self.assertEqual(aliases[short],aliases[long])
                self.assertEqual(os.readlink(bin/short),str(BASE/'scripts/filter_cli.py'))
            result=subprocess.run([str(bin/'agy-filter-log'),'--summary'],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(helper['install'](BASE,bin),0)
            old.unlink();old.symlink_to('/unrelated')
            with self.assertRaises(RuntimeError):helper['install'](BASE,bin)
            self.assertEqual(os.readlink(old),'/unrelated')

    def test_migration_preserves_unknown_and_runtime(self):
        mod=runpy.run_path(str(BASE/'scripts/migrate-layout.py')); migrate=mod['migrate']
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/'old';target.mkdir()
            fake=target/'filter_cli.py';fake.write_text("from pathlib import Path\nimport os\nos.umask(0o077)\np=Path(__file__).parent/'runtime-sessions';p.mkdir(exist_ok=True);(p/'registry.lock').touch(mode=0o600);print('No protected sessions running.')\n")
            moved=target/'policy.py';moved.write_text('legacy source')
            unknown=target/'personal.txt';unknown.write_text('unknown')
            log=target/'logs';log.mkdir();(log/'blocked.jsonl').write_text('local')
            legacy={p.name:{'new':'src/ai_privacy_filter/'+p.name,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in (fake,moved)}
            migrate.__globals__['LEGACY']=legacy
            with redirect_stdout(StringIO()):
                migrate(target,apply=False,links=False)
                self.assertTrue(moved.exists())
                backup=migrate(target,apply=True,links=False)
            self.assertFalse(moved.exists());self.assertEqual((backup/'policy.py').read_text(),'legacy source')
            self.assertEqual(unknown.read_text(),'unknown');self.assertEqual((log/'blocked.jsonl').read_text(),'local')
            self.assertTrue((target/'src/ai_privacy_filter/policy.py').exists())
            self.assertTrue((target/'filter_cli.py').exists())
            # python -m zipfile -e and GitHub uploads can leave every script 0644.
            # Simulate a byte-identical reapply with those modes missing and
            # verify the normal installed symlink can execute without python3.
            helper=runpy.run_path(str(BASE/'scripts/install_links.py'))
            for name in helper['EXECUTABLES']:
                (target/name).chmod(0o644)
            bin_dir=Path(d)/'bin'
            with redirect_stdout(StringIO()):
                migrate(target,apply=True,links=True,bin_dir=bin_dir)
            for name in helper['EXECUTABLES']:
                self.assertTrue((target/name).stat().st_mode&stat.S_IXUSR,name)
            result=subprocess.run([str(bin_dir/'ai-privacy-filter'),'status'],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('No protected sessions running.',result.stdout)
            (target/'scripts/filter_cli.py').chmod(0o644)
            self.assertEqual(helper['install'](target,bin_dir),0)
            self.assertTrue((target/'scripts/filter_cli.py').stat().st_mode&stat.S_IXUSR)
            result=subprocess.run([str(bin_dir/'ai-privacy-filter'),'--help'],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)

if __name__=='__main__': unittest.main()
