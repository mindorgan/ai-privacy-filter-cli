# Install the Linux CLI filter inside an existing Ubuntu/Debian WSL2 distro.
[CmdletBinding()]
param(
    [string]$Distro = 'Ubuntu',
    [switch]$InstallPrerequisites,
    [switch]$Check,
    [switch]$Migrate
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')
$wsl = Get-AiFilterWsl -Distro $Distro
if ($InstallPrerequisites) {
    Write-Host "Installing Linux prerequisites in '$Distro' with apt; sudo can ask for your Linux password."
    & $wsl --distribution $Distro --exec sudo apt-get update
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $wsl --distribution $Distro --exec sudo apt-get install -y python3 python3-venv bubblewrap curl ca-certificates
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
& $wsl --distribution $Distro --exec /usr/bin/python3 --version
if ($LASTEXITCODE -ne 0) {
    throw 'Python 3.9+ must be installed inside the Linux distribution. Retry with -InstallPrerequisites or install manually.'
}
$source = (Resolve-Path (Join-Path $PSScriptRoot '..')).ProviderPath
$payload = @{ source = $source; check = [bool]$Check; migrate = [bool]$Migrate }
$code = @'
import base64
import configparser
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

os.umask(0o077)
if sys.version_info < (3, 9):
    sys.exit('Python 3.9 or newer is required.')
if os.geteuid() == 0:
    sys.exit('Run with a normal WSL Linux user, not root.')
# Require explicit interop opt-out (the Linux launcher also enforces its guard).
conf = configparser.ConfigParser(interpolation=None)
conf.read('/etc/wsl.conf')
if (conf.getboolean('interop', 'enabled', fallback=True) or
        conf.getboolean('interop', 'appendWindowsPath', fallback=True)):
    sys.exit('Disable Windows interop in /etc/wsl.conf and restart WSL; see windows/README.md.')
# Match the runtime guard: systemd-based WSL can also register WSLInterop-late.
interop_error = 'Windows interop is still active or unverifiable. See windows/README.md; do not bypass the check.'
def validate_live_interop(registry, interop_socket):
    try:
        if interop_socket and Path(interop_socket).is_socket():
            sys.exit(interop_error)
        for registration in registry.glob('WSLInterop*'):
            if registration.read_text().splitlines()[0].strip().lower() != 'disabled':
                sys.exit(interop_error)
    except (OSError, IndexError):
        sys.exit(interop_error)
validate_live_interop(Path('/proc/sys/fs/binfmt_misc'), os.environ.get('WSL_INTEROP'))
data = json.loads(base64.b64decode(sys.argv[1]))
try:
    source = Path(subprocess.check_output(['wslpath', '-a', data['source']], text=True).strip())
except (OSError, subprocess.CalledProcessError):
    sys.exit('Cannot translate the Windows source path. Extract the package on a regular local drive.')
if not source.is_dir():
    sys.exit('The Windows package directory is not mounted in this WSL distribution.')
required = {
    'README.md',
    'pyproject.toml',
    'install.sh',
    'enable-filter-path.sh',
    'disable-filter-path.sh',
    'filter_cli.py',
    'src/ai_privacy_filter/__init__.py',
    'src/ai_privacy_filter/filter_cli.py',
    'src/ai_privacy_filter/filter_addon.py',
    'src/ai_privacy_filter/policy.py',
    'src/ai_privacy_filter/metadata_scope.py',
    'src/ai_privacy_filter/external_mcp.py',
    'src/ai_privacy_filter/route_exceptions.py',
    'src/ai_privacy_filter/linux_guard.py',
    'src/ai_privacy_filter/path_shims.py',
    'scripts/filter_cli.py',
    'scripts/path_shims.py',
    'scripts/install_links.py',
    'scripts/build-release.py',
    'scripts/migrate-layout.py',
    'scripts/legacy-v1.7.json',
}
optional = {
    'docs/README.en.md',
    'docs/README.de.md',
    'docs/README.ta.md',
    '.gitignore',
    'scripts/run-filter.sh',
    'scripts/start-claude.sh',
    'scripts/start-codex.sh',
    'scripts/start-antigravity.sh',
    'scripts/start-claude-remote.sh',
    'scripts/stop-claude.sh',
    'scripts/stop-codex.sh',
    'scripts/stop-antigravity.sh',
    'scripts/stop-filter.sh',
    'scripts/stop-filter.command',
    'scripts/show-claude-log.sh',
    'scripts/show-codex-log.sh',
    'scripts/show-antigravity-log.sh',
    'tests/test_policy.py',
    'tests/test_claude_remote_policy.py',
    'tests/test_filter_cli.py',
    'tests/test_linux_guard.py',
    'tests/test_block_log.py',
    'tests/test_path_shims.py',
    'tests/test_metadata_scope.py',
    'tests/test_external_mcp.py',
    'tests/test_route_exceptions.py',
    'tests/test_layout.py',
    'windows/README.md',
    'windows/README.en.md',
    'windows/README.de.md',
    'windows/README.ta.md',
    'windows/common.ps1',
    'windows/install.ps1',
    'windows/run.ps1',
    'windows/test_launcher.py',
}
missing = [name for name in sorted(required)
           if not (source/name).is_file() or (source/name).is_symlink()]
if missing:
    sys.exit('Missing required source files: ' + ', '.join(missing))
files = sorted(required | {name for name in optional
                          if (source/name).is_file() and not (source/name).is_symlink()})
home = Path.home()
target = home/'.local/share/ai-privacy-filter'
target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
if not target.parent.resolve().is_relative_to(home.resolve()):
    sys.exit('The installation parent resolves outside the Linux home directory.')
if target.is_symlink():
    sys.exit('Refusing a symlink as the installation directory.')
def contents(path):
    raw = path.read_bytes()
    if path.suffix in {'.py', '.sh'}:
        return raw.replace(b'\r\n', b'\n')
    return raw
if target.exists():
    if not target.is_dir():
        sys.exit('Installation path is not a directory.')
    # Retrying the same package is fine. Never overwrite an existing installation or runtime.
    changed = [name for name in files
               if not (target/name).is_file() or (target/name).is_symlink()
               or hashlib.sha256(contents(source/name)).digest() != hashlib.sha256((target/name).read_bytes()).digest()]
    if changed:
        if not data.get('migrate'):
            sys.exit('A different installation is already present. Close protected sessions and re-run with -Migrate to review/back up a verified v1.7 layout; no changes made.')
        result=subprocess.call([sys.executable,str(source/'scripts/migrate-layout.py'),str(target),'--apply'])
        if result:sys.exit(result)
    print('The same source package is already staged; retrying setup.')
else:
    stage = Path(tempfile.mkdtemp(prefix='.ai-privacy-filter-install-', dir=target.parent))
    try:
        for name in files:
            dest = stage/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(contents(source/name))
            dest.chmod(0o700 if dest.suffix in {'.sh', '.py'} else 0o600)
        if target.exists() or target.is_symlink():
            sys.exit('Installation directory appeared during setup; refusing to overwrite it.')
        stage.rename(target)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    print('Copied source files only to ' + str(target))
# WSL --exec does not guarantee login-shell PATH. Include Linux user bin locations.
os.environ['PATH'] = os.pathsep.join((str(home/'.local/bin'), str(home/'.cargo/bin'), os.environ.get('PATH', '')))
if not shutil.which('uv'):
    sys.exit('uv is required inside WSL. Install it from https://docs.astral.sh/uv/getting-started/installation/ then retry.')
args = ['/bin/bash', str(target/'install.sh')]
if data['check']:
    args.append('--check')
sys.exit(subprocess.call(args, cwd=target))
'@
Invoke-AiFilterWslPython -Wsl $wsl -Distro $Distro -Code $code -Payload $payload
if ($global:AiFilterExitCode -eq 0) {
    Write-Host "Installed in '$Distro'. Use windows\run.ps1 or the filtered entry points in the Linux shell."
}
exit $global:AiFilterExitCode
