"""Install exact known launcher symlinks; never overwrite unrelated links/files."""
from pathlib import Path
import os
import tempfile
import stat
import sys

BASE=Path(__file__).resolve().parents[1]
LINKS={
 'ai-privacy-filter':'filter_cli.py',
 'claude-filtered':'claude-filtered.py','codex-filtered':'codex-filtered.py','antigravity-filtered':'antigravity-filtered.py',
 'claude-filter-log':'filter-log.py','codex-filter-log':'codex-filter-log.py','antigravity-filter-log':'antigravity-filter-log.py',
 'claude-filter-stop':'stop-filter.py','codex-filter-stop':'stop-codex-filter.py','antigravity-filter-stop':'stop-antigravity-filter.py',
 'agy-filtered':'antigravity-filtered.py','agy-filter-log':'antigravity-filter-log.py','agy-filter-stop':'stop-antigravity-filter.py',
}
# ZIP extraction and some web uploads discard POSIX execute bits. Restore
# only these known public entry points, never modules, runtime or user files.
EXECUTABLES=(
 'install.sh','enable-filter-path.sh','disable-filter-path.sh','filter_cli.py',
 'scripts/filter_cli.py','scripts/path_shims.py','scripts/install_links.py','scripts/build-release.py','scripts/migrate-layout.py',
 'scripts/run-filter.sh','scripts/start-claude.sh','scripts/start-codex.sh','scripts/start-antigravity.sh','scripts/start-claude-remote.sh',
 'scripts/stop-claude.sh','scripts/stop-codex.sh','scripts/stop-antigravity.sh','scripts/stop-filter.sh','scripts/stop-filter.command',
 'scripts/show-claude-log.sh','scripts/show-codex-log.sh','scripts/show-antigravity-log.sh',
)

def restore_executable_modes(base=BASE):
    base=Path(base).resolve()
    changed=[]
    for name in EXECUTABLES:
        p=base/name
        if any(a.is_symlink() for a in (p,*[a for a in p.parents if base in a.parents])):
            raise RuntimeError(f'Refusing symlinked entry point: {p}')
        try: st=p.lstat()
        except FileNotFoundError:
            # Older WSL copies can omit the optional convenience scripts.
            if name in ('scripts/filter_cli.py','scripts/install_links.py','install.sh'):
                raise RuntimeError(f'Missing required entry point: {p}')
            continue
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid():
            raise RuntimeError(f'Refusing non-regular or foreign entry point: {p}')
        mode=stat.S_IMODE(st.st_mode)
        if not mode&stat.S_IXUSR:
            p.chmod(mode|stat.S_IXUSR);changed.append((p,mode))
    return changed

def install(base=BASE,bin_dir=None):
    base=Path(base).resolve(); bin_dir=Path(bin_dir or Path.home()/'.local/bin')
    launcher=base/'scripts/filter_cli.py'
    if not launcher.is_file() or launcher.is_symlink(): raise RuntimeError('Missing source launcher.')
    bin_dir.mkdir(parents=True,exist_ok=True)
    changes=[]
    for name,legacy in LINKS.items():
        dst=bin_dir/name
        if dst.is_symlink():
            old=os.readlink(dst)
            if old==str(launcher): continue
            if old!=str(base/legacy): raise RuntimeError(f'Existing unrelated link, not replacing: {dst}')
            changes.append((dst,old))
        elif dst.exists(): raise RuntimeError(f'Existing file, not replacing: {dst}')
        else: changes.append((dst,None))
    completed=[]
    try:
        restore_executable_modes(base)
        for dst,old in changes:
            if old is None:
                dst.symlink_to(launcher)
            else:
                if not dst.is_symlink() or os.readlink(dst)!=old: raise RuntimeError(f'Link changed during installation: {dst}')
                with tempfile.TemporaryDirectory(dir=bin_dir,prefix='.aipf-link-') as tmp:
                    src=Path(tmp)/'link';src.symlink_to(launcher);os.replace(src,dst)
            completed.append((dst,old))
    except BaseException:
        for dst,old in reversed(completed):
            if dst.is_symlink() and os.readlink(dst)==str(launcher):
                dst.unlink()
                if old is not None: dst.symlink_to(old)
        raise
    return len(changes)

if __name__=='__main__':
    try: print(f'Installed/updated {install()} known CLI links; unrelated files untouched.')
    except (OSError,RuntimeError) as exc: print(exc,file=sys.stderr);raise SystemExit(1)
