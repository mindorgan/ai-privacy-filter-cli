# Install the Linux CLI filter inside an existing Ubuntu/Debian WSL2 distro.
[CmdletBinding()]
param(
    [string]$Distro = 'Ubuntu',
    [switch]$InstallPrerequisites,
    [switch]$Check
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
$payload = @{ source = $source; check = [bool]$Check }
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
registration = Path('/proc/sys/fs/binfmt_misc/WSLInterop')
if registration.exists() and registration.read_text().splitlines()[0].strip() == 'enabled':
    sys.exit('Windows interop is still active. Close sessions, restart WSL and retry.')
data = json.loads(base64.b64decode(sys.argv[1]))
try:
    source = Path(subprocess.check_output(['wslpath', '-a', data['source']], text=True).strip())
except (OSError, subprocess.CalledProcessError):
    sys.exit('Cannot translate the Windows source path. Extract the package on a regular local drive.')
if not source.is_dir():
    sys.exit('The Windows package directory is not mounted in this WSL distribution.')
required = {
    'filter_cli.py', 'linux_guard.py', 'filter_addon.py', 'metadata_scope.py', 'external_mcp.py', 'route_exceptions.py', 'policy.py', 'install.sh',
    'path_shims.py', 'enable-filter-path.sh', 'disable-filter-path.sh',
    'README.md', 'claude-filtered.py', 'codex-filtered.py', 'antigravity-filtered.py',
    'start-claude.sh', 'start-codex.sh', 'start-antigravity.sh',
    'stop-filter.sh', 'show-claude-log.sh', 'show-codex-log.sh', 'show-antigravity-log.sh',
}
optional = {
    'README.en.md', 'README.de.md', 'README.ta.md',
    'test_path_shims.py', 'test_block_log.py', 'test_metadata_scope.py', 'test_external_mcp.py', 'test_route_exceptions.py',
    'requirements.txt', 'run-filter.sh', 'test_policy.py', 'test_claude_remote_policy.py',
    'test_filter_cli.py', 'test_linux_guard.py', 'filter-log.py',
    'codex-filter-log.py', 'antigravity-filter-log.py', 'stop-filter.py',
    'stop-codex-filter.py', 'stop-antigravity-filter.py', 'start-claude-remote.sh',
    'stop-codex.sh', 'stop-antigravity.sh', 'stop-claude.sh',
    'claude-network.sb', 'codex-network.sb', 'antigravity-cli-network.sb',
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
        sys.exit('A different installation is already present. Stop protected sessions, back up '
                 + str(target) + ' and retry with a fresh directory. No existing files were changed.')
    print('The same source package is already staged; retrying setup.')
else:
    stage = Path(tempfile.mkdtemp(prefix='.ai-privacy-filter-install-', dir=target.parent))
    try:
        for name in files:
            dest = stage/name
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
