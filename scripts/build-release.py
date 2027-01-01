#!/usr/bin/env python3
"""Build a source-only portable ZIP; no user data, binaries, or runtime state."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib

BASE=Path(__file__).resolve().parents[1]
FILES=(
 'README.md','docs/README.en.md','docs/README.de.md','docs/README.ta.md','pyproject.toml','.gitignore',
 'install.sh','enable-filter-path.sh','disable-filter-path.sh','filter_cli.py',
 'src/ai_privacy_filter/__init__.py','src/ai_privacy_filter/filter_cli.py','src/ai_privacy_filter/filter_addon.py','src/ai_privacy_filter/policy.py','src/ai_privacy_filter/metadata_scope.py','src/ai_privacy_filter/external_mcp.py','src/ai_privacy_filter/route_exceptions.py','src/ai_privacy_filter/linux_guard.py','src/ai_privacy_filter/path_shims.py',
 'scripts/filter_cli.py','scripts/path_shims.py','scripts/install_links.py','scripts/build-release.py','scripts/migrate-layout.py','scripts/legacy-v1.7.json',
 'scripts/run-filter.sh','scripts/start-claude.sh','scripts/start-codex.sh','scripts/start-antigravity.sh','scripts/start-claude-remote.sh','scripts/stop-claude.sh','scripts/stop-codex.sh','scripts/stop-antigravity.sh','scripts/stop-filter.sh','scripts/stop-filter.command','scripts/show-claude-log.sh','scripts/show-codex-log.sh','scripts/show-antigravity-log.sh',
 'tests/test_policy.py','tests/test_claude_remote_policy.py','tests/test_filter_cli.py','tests/test_linux_guard.py','tests/test_block_log.py','tests/test_path_shims.py','tests/test_metadata_scope.py','tests/test_external_mcp.py','tests/test_route_exceptions.py','tests/test_layout.py',
 'windows/README.md','windows/README.en.md','windows/README.de.md','windows/README.ta.md','windows/common.ps1','windows/install.ps1','windows/run.ps1','windows/test_launcher.py',
)
def main():
    dist=BASE/'dist';dist.mkdir(exist_ok=True)
    out=dist/'ai-privacy-filter-cli-v1.8.1.zip';tmp=out.with_suffix('.tmp')
    with ZipFile(tmp,'w',compression=ZIP_DEFLATED) as archive:
        for name in FILES:
            source=BASE/name
            if not source.is_file() or source.is_symlink(): raise SystemExit(f'Missing or non-regular source: {name}')
            archive.write(source,f'ai-privacy-filter/{name}')
    with ZipFile(tmp) as archive:
        if archive.testzip() is not None or len(archive.namelist())!=len(FILES): raise SystemExit('Invalid ZIP')
    tmp.replace(out)
    sha=hashlib.sha256(out.read_bytes()).hexdigest();(dist/(out.name+'.sha256')).write_text(f'{sha}  {out.name}\n')
    print(f'{out}: {len(FILES)} source-only files, SHA256 {sha}')
if __name__=='__main__':main()
