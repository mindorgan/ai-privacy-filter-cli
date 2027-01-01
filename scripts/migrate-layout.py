#!/usr/bin/env python3
"""Safely migrate one verified v1.7 source tree in place; never move runtime/user data."""
from pathlib import Path
import argparse
import datetime
import fcntl
import hashlib
import json
import os
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile
from contextlib import contextmanager

SOURCE=Path(__file__).resolve().parents[1]
LEGACY=json.loads((SOURCE/'scripts/legacy-v1.7.json').read_text())['files']
FILES=runpy.run_path(str(SOURCE/'scripts/build-release.py'))['FILES']
# WSL copies only its own backend; do not require macOS VM files during migration.
if sys.platform != 'darwin': FILES=tuple(x for x in FILES if not x.startswith('macos_vm/') and x!='tests/test_macos_vm_config.py')

def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def verify_path(root,name):
    path=root/name
    if any(part.is_symlink() for part in (path,*[p for p in path.parents if p!=root and root in p.parents])):
        raise RuntimeError(f'Refusing symlinked source/destination: {name}')
    return path

def plan(target):
    target=Path(target).resolve()
    if target==SOURCE: raise RuntimeError('Use a separate v1.7 target, not the v1.8 source tree.')
    if not target.is_dir(): raise RuntimeError('Target must already be the old installation directory.')
    old=[]; put=[]; remove=[]
    for name,info in LEGACY.items():
        p=verify_path(target,name)
        if not p.exists(): continue
        if not p.is_file() or (digest(p)!=info['sha256'] and not (name in FILES and digest(p)==digest(SOURCE/name))):
            raise RuntimeError(f'Unrecognized or modified legacy source; left untouched: {name}. Back up/review before retrying.')
        old.append(name)
        if name not in FILES: remove.append(name)
    for name in FILES:
        src=verify_path(SOURCE,name); dst=verify_path(target,name)
        if not src.is_file(): raise RuntimeError(f'Missing v1.8 source: {name}')
        if dst.exists():
            if not dst.is_file(): raise RuntimeError(f'Non-file destination: {name}')
            if digest(dst)==digest(src): continue
            if name not in LEGACY or digest(dst)!=LEGACY[name]['sha256']:
                raise RuntimeError(f'Unrecognized destination; left untouched: {name}')
        put.append(name)
    if 'filter_cli.py' not in old and not (target/'scripts/filter_cli.py').exists():
        raise RuntimeError('Target does not contain a recognizable v1.7 launcher.')
    return old,put,remove

@contextmanager
def stopped(target):
    old=target/'filter_cli.py'
    result=subprocess.run([sys.executable,str(old),'status','all'],cwd=target,capture_output=True,text=True,timeout=15)
    if result.returncode or result.stdout.strip()!='No protected sessions running.':
        raise RuntimeError('Cannot verify all protected sessions stopped. Close them yourself and retry; nothing was stopped.')
    registry=target/'runtime-sessions'; lock=registry/'registry.lock'
    fd=os.open(lock,os.O_RDWR|os.O_NOFOLLOW)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:raise RuntimeError('Unsafe registry lock.')
        fcntl.flock(fd,fcntl.LOCK_EX)
        for entry in registry.glob('s-*'):
            if not entry.is_dir() or entry.is_symlink():raise RuntimeError('Unexpected runtime registry entry; refusing migration.')
            p=entry/'lock'
            try: candidate=os.open(p,os.O_RDONLY|os.O_NOFOLLOW)
            except FileNotFoundError: continue
            try:
                try: fcntl.flock(candidate,fcntl.LOCK_SH|fcntl.LOCK_NB)
                except BlockingIOError: raise RuntimeError('A protected session started during migration; close it and retry.') from None
            finally:os.close(candidate)
        yield
    finally:os.close(fd)

def copy_atomic(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.aipf-layout-',dir=dst.parent);os.close(fd)
    try:shutil.copy2(src,tmp);os.replace(tmp,dst)
    finally:Path(tmp).unlink(missing_ok=True)

def migrate(target,*,apply=False,links=True,bin_dir=None):
    target=Path(target).resolve(); old,put,remove=plan(target)
    print(f'Target: {target}\nKnown source files: {len(old)} | install/update: {len(put)} | archive/remove moved: {len(remove)}')
    if not apply:
        print('Dry run only. No files changed. Re-run with --apply after closing active protected sessions.');return None
    with stopped(target):
        old,put,remove=plan(target)
        backup_parent=target.parent/'.aipf-layout-backups'
        backup_parent.mkdir(mode=0o700,exist_ok=True)
        st=backup_parent.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:raise RuntimeError('Backup parent must be private and user-owned.')
        backup=Path(tempfile.mkdtemp(prefix=target.name+'-v1.7-',dir=backup_parent))
        for name in old: copy_atomic(target/name,backup/name)
        print(f'Private source backup: {backup}')
        changed=[]; deleted=[]
        try:
            for name in put:
                copy_atomic(SOURCE/name,target/name);changed.append(name)
            for name in remove:
                (target/name).unlink();deleted.append(name)
            helper=runpy.run_path(str(SOURCE/'scripts/install_links.py'))
            # Even a byte-identical re-apply must restore executable modes dropped by ZIP extraction.
            helper['restore_executable_modes'](target)
            if links:
                helper['install'](target,bin_dir=bin_dir)
        except BaseException:
            for name in reversed(changed+deleted):
                if (backup/name).is_file():copy_atomic(backup/name,target/name)
                else:(target/name).unlink(missing_ok=True)
            raise
    print('Layout migrated. Unknown files, logs, runtime, vendor executables and personal policy files unchanged.')
    print('Re-source enable-filter-path.sh in existing shells; cached v1.7 shims still use the compatibility launcher.')
    return backup

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('target');parser.add_argument('--apply',action='store_true');parser.add_argument('--no-links',action='store_true',help='Do not update installed user-bin symlinks (e.g. repository checkout).')
    opts=parser.parse_args()
    try:migrate(opts.target,apply=opts.apply,links=not opts.no_links)
    except (OSError,RuntimeError,subprocess.SubprocessError) as exc:print(f'Migration refused: {exc}',file=sys.stderr);raise SystemExit(1)
