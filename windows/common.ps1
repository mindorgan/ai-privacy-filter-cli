# Shared WSL helpers. Compatible with Windows PowerShell 5.1 and PowerShell 7.
function Get-AiFilterWsl {
    param([Parameter(Mandatory=$true)][string]$Distro)
    if ($Distro -notmatch '^[A-Za-z0-9_.-]+$' -or $Distro.StartsWith('-')) {
        throw 'Use an exact Ubuntu/Debian WSL distribution name, e.g. Ubuntu-24.04.'
    }
    # Use the Windows system executable, not an arbitrary executable on PATH.
    $wsl = Join-Path $env:SystemRoot 'System32\wsl.exe'
    $nativeWsl = Join-Path $env:SystemRoot 'Sysnative\wsl.exe'
    if (Test-Path -LiteralPath $nativeWsl -PathType Leaf) { $wsl = $nativeWsl }
    if (-not (Test-Path -LiteralPath $wsl -PathType Leaf)) {
        throw 'WSL2 is required. Install it yourself with: wsl --install -d Ubuntu'
    }
    # WSL versions can emit UTF-16 or UTF-8 console output. Ignore NUL/BOM.
    $lines = @(& $wsl --list --verbose)
    if ($LASTEXITCODE -ne 0) {
        throw 'Cannot list WSL distributions. Run wsl --list --verbose and check your WSL installation.'
    }
    $clean = @($lines | ForEach-Object { ([string]$_).Replace([string][char]0, '').Trim([char]0xFEFF) })
    $pattern = '^\s*\*?\s*' + [regex]::Escape($Distro) + '\s+.+?\s+([12])\s*$'
    foreach ($line in $clean) {
        if ($line -match $pattern) {
            if ($Matches[1] -ne '2') {
                throw "WSL1 is not supported. Convert explicitly: wsl --set-version $Distro 2"
            }
            return [string]$wsl
        }
    }
    throw "WSL2 distribution '$Distro' not found. Run wsl --list --verbose, then specify -Distro. To install Ubuntu yourself: wsl --install -d Ubuntu"
}

function ConvertTo-AiFilterBase64 {
    param([Parameter(Mandatory=$true)][AllowEmptyString()][string]$Text)
    [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($Text))
}

function Invoke-AiFilterWslPython {
    param(
        [Parameter(Mandatory=$true)][string]$Wsl,
        [Parameter(Mandatory=$true)][string]$Distro,
        [Parameter(Mandatory=$true)][string]$Code,
        [Parameter(Mandatory=$true)]$Payload
    )
    # Base64 is argument framing, not encryption. Do not pass secrets on the command line.
    # This avoids PowerShell 5.1's native quoting of embedded quotes/empty arguments.
    $encodedCode = ConvertTo-AiFilterBase64 $Code
    $encodedArgs = ConvertTo-AiFilterBase64 (ConvertTo-Json -InputObject $Payload -Depth 12 -Compress)
    $runner = 'import base64,sys;exec(base64.b64decode(sys.argv.pop(1)))'
    & $Wsl --distribution $Distro --exec /usr/bin/python3 -c $runner $encodedCode $encodedArgs
    $global:AiFilterExitCode = $LASTEXITCODE
    if ($null -eq $global:AiFilterExitCode) { $global:AiFilterExitCode = 1 }
}
