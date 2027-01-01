#!/usr/bin/env python3
"""Build a source-only portable ZIP; no user data, binaries, or runtime state."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo
import hashlib

BASE=Path(__file__).resolve().parent
FILES=(
    'README.md','README.en.md','README.de.md','README.ta.md','install.sh','path_shims.py','enable-filter-path.sh','disable-filter-path.sh','filter_cli.py','policy.py','filter_addon.py','metadata_scope.py','external_mcp.py','route_exceptions.py','linux_guard.py',
    'claude-filtered.py','codex-filtered.py','antigravity-filtered.py',
    'filter-log.py','codex-filter-log.py','antigravity-filter-log.py',
    'stop-filter.py','stop-codex-filter.py','stop-antigravity-filter.py',
    'start-claude.sh','start-codex.sh','start-antigravity.sh','start-claude-remote.sh',
    'stop-claude.sh','stop-codex.sh','stop-antigravity.sh','stop-filter.sh','stop-filter.command',
    'show-claude-log.sh','show-codex-log.sh','show-antigravity-log.sh','run-filter.sh',
    'test_policy.py','test_claude_remote_policy.py','test_filter_cli.py','test_linux_guard.py','test_block_log.py','test_path_shims.py','test_metadata_scope.py','test_external_mcp.py','test_route_exceptions.py',
    'windows/README.md','windows/README.en.md','windows/README.de.md','windows/README.ta.md','windows/common.ps1','windows/install.ps1','windows/run.ps1','windows/test_launcher.py',
    'build-release.py','.gitignore',
)
def main():
    dist=BASE/'dist';dist.mkdir(exist_ok=True)
    out=dist/'ai-privacy-filter-cli-v1.7.zip'
    tmp=out.with_suffix('.tmp')
    with ZipFile(tmp,'w',compression=ZIP_DEFLATED) as archive:
        for name in FILES:
            source=BASE/name
            if not source.is_file() or source.is_symlink():
                raise SystemExit(f'Missing or non-regular source: {name}')
            archive.write(source, f'ai-privacy-filter/{name}')
    with ZipFile(tmp) as archive:
        if archive.testzip() is not None or len(archive.namelist())!=len(FILES):
            raise SystemExit('Invalid ZIP')
    tmp.replace(out)
    sha=hashlib.sha256(out.read_bytes()).hexdigest()
    (dist/(out.name+'.sha256')).write_text(f'{sha}  {out.name}\n')
    print(f'{out}: {len(FILES)} source-only files, SHA256 {sha}')
if __name__=='__main__': main()
