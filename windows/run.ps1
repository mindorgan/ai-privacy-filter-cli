# Launch the Linux filter in WSL2. Example:
# .\windows\run.ps1 -Action run -Provider claude -ArgumentList @('--resume')
[CmdletBinding()]
param(
    [string]$Distro = 'Ubuntu',
    [ValidateSet('run','check','stop','logs','status')]
    [string]$Action = 'run',
    [ValidateSet('claude','codex','antigravity','all')]
    [string]$Provider = 'claude',
    [string]$WorkingDirectory = '~',
    [AllowEmptyCollection()]
    [AllowEmptyString()]
    [string[]]$ArgumentList = @()
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')
if ($Provider -eq 'all' -and $Action -notin @('stop','status')) {
    throw '-Provider all is supported only for -Action stop or status.'
}
$wsl = Get-AiFilterWsl -Distro $Distro
$payload = @{
    action = $Action
    provider = $Provider
    cwd = $WorkingDirectory
    arguments = @($ArgumentList)
}
$code = @'
import base64
import json
import os
from pathlib import Path
import sys

if sys.version_info < (3, 9):
    sys.exit('Python 3.9 or newer is required.')
if os.geteuid() == 0:
    sys.exit('Run with a normal WSL Linux user, not root.')
data = json.loads(base64.b64decode(sys.argv[1]))
home = Path.home()
root = home/'.local/share/ai-privacy-filter'
script = root/'scripts/filter_cli.py'
if not script.is_file():
    sys.exit('The filter is not installed in this WSL distribution. Run windows/install.ps1.')
os.environ['PATH'] = os.pathsep.join((str(home/'.local/bin'), str(home/'.cargo/bin'), os.environ.get('PATH', '')))
try:
    cwd = Path(data['cwd']).expanduser()
    if not cwd.is_absolute():
        cwd = home/cwd
    os.chdir(cwd)
except OSError as exc:
    sys.exit('Cannot open the Linux working directory: ' + str(exc))
args = [sys.executable, str(script), data['action'], data['provider'], *data['arguments']]
# Keep the original WSL terminal for TTY programs (no pipeline or captured process).
os.execv(sys.executable, args)
'@
Invoke-AiFilterWslPython -Wsl $wsl -Distro $Distro -Code $code -Payload $payload
exit $global:AiFilterExitCode
