# Windows installation and usage (WSL2)

[한국어](README.md) · [English](README.en.md) · [Deutsch](README.de.md) · [தமிழ்](README.ta.md)

Native Windows applications and CLIs are not supported. **Install and run the Linux CLI and filter together under Ubuntu or Debian on Windows with WSL2.** The filter uses a separate Linux network namespace, so it does not modify the Windows-wide firewall, certificate store, or network settings. If WSL2 is unavailable or network isolation checks fail, the CLI will not start. It does not automatically switch to an unprotected Windows CLI.

## 1. Set up WSL2

In PowerShell:

```powershell
wsl --list --verbose
```

If you do not have an installed distribution, follow the [official Microsoft WSL installation guide](https://learn.microsoft.com/windows/wsl/install) to install one yourself.

```powershell
wsl --install -d Ubuntu
```

Restart Windows if necessary, launch Ubuntu, create a regular Linux user account, and confirm that VERSION is **2** in the output of `wsl --list --verbose`. If you installed a distribution with a different name (such as `Ubuntu-24.04` or `Debian`), specify it using the `-Distro` option in the commands below. WSL1 is not supported.

## 2. Disable Windows executable interoperability (interop) in WSL

Windows executables can bypass Linux network isolation, so interop must be disabled in the WSL distribution used for the filter.

In the Ubuntu/Linux terminal, run `sudoedit /etc/wsl.conf` and add or update these entries while preserving your existing settings:

```ini
[interop]
enabled=false
appendWindowsPath=false
```

If the section already exists, update the existing entries rather than creating a duplicate section. This setting affects all WSL workloads in that distribution. For example, it disables calling Windows executables such as `notepad.exe`, `powershell.exe`, or Windows VS Code commands directly from Linux. If you are concerned about disrupting existing workflows, use a dedicated WSL2 distribution.

Save any work running in WSL. In Windows PowerShell, terminate and restart only the relevant distribution:

```powershell
wsl --terminate Ubuntu
wsl -d Ubuntu
```

If a full WSL restart is necessary, save all your work first and then use `wsl --shutdown`. The installer neither changes these settings nor forcibly terminates WSL.

## 3. Installation

Within the Linux distribution, you need Python 3.9 or later, bubblewrap, uv, and the **Linux version** of whichever CLI you want to use (Claude Code, Codex, or Antigravity). Install uv using the [official installation instructions](https://docs.astral.sh/uv/getting-started/installation/). Follow each AI provider's official documentation to install and sign in to its Linux CLI. Windows executables cannot be used in their place.

Extract the filter project onto a regular local Windows drive. In PowerShell, navigate to the project folder and run:

```powershell
.\windows\install.ps1 -Distro Ubuntu
```

If basic Linux packages such as Python or bubblewrap are not installed yet, opt in explicitly:

```powershell
.\windows\install.ps1 -Distro Ubuntu -InstallPrerequisites
```

Only when this option is specified does the installer run `sudo apt-get` inside Linux, which may prompt for your Linux user password. The script does not automatically install Windows features or WSL, and does not modify system certificates or the firewall. If a script execution policy blocks the file, review the file before running it, or install from the Linux terminal in compliance with your organization's policy. There is no need to change the global Windows execution policy.

The installation directory inside the WSL distribution is `~/.local/share/ai-privacy-filter`. Only the files explicitly included in the distribution's source list are copied to your Linux home. **Existing Mac logs, sessions, keys, certificates, executables, the vendor directory, and runtime data are not copied.** You can retry with the same package if installation fails. If the source differs from the existing installation, the installer stops rather than overwriting it. To upgrade, first exit all existing protected sessions, move the existing installation directory to a backup name, and then install the new package. New sessions use a fresh policy snapshot; updating the files does not change the policy of a running session.

Add `-Check` if you also want to run the verification checks at installation time. After installation, the actual CLI still refuses to launch if network isolation or proxy checks fail.

## 4. Running the CLI and viewing logs

If your Linux project is located at `~/my-project`, run the following commands in PowerShell:

```powershell
.\windows\run.ps1 -Distro Ubuntu -Provider claude -WorkingDirectory '~/my-project'
.\windows\run.ps1 -Distro Ubuntu -Provider codex -WorkingDirectory '~/my-project'
.\windows\run.ps1 -Distro Ubuntu -Provider antigravity -WorkingDirectory '~/my-project'
```

Pass CLI arguments as explicit arrays:

```powershell
.\windows\run.ps1 -Distro Ubuntu -Provider claude -ArgumentList @('--resume')
.\windows\run.ps1 -Distro Ubuntu -Provider codex -ArgumentList @('resume','--last')
```

`-WorkingDirectory` takes a Linux path and defaults to the WSL user's home directory. The runner does not automatically switch to the current Windows folder. Keep projects in the WSL Linux home directory when possible. You can also run `claude-filtered`, `codex-filtered`, or `antigravity-filtered` directly from a Linux terminal.

Multiple protected sessions of the same or different providers can run simultaneously. Each session uses its own ephemeral localhost proxy port, temporary certificate, and policy snapshot. Resource consumption increases with the number of sessions. This does not protect native Windows applications.

If you want ordinary `claude`, `codex`, or `agy` commands to use the protected wrappers, explicitly opt in from the WSL Linux shell:

```sh
source /absolute/path/to/ai-privacy-filter/enable-filter-path.sh
# Later, restore the original commands:
source /absolute/path/to/ai-privacy-filter/disable-filter-path.sh
```

For the standard WSL installation, the absolute path is the Linux user's home directory followed by `.local/share/ai-privacy-filter` (or use `$HOME/.local/share/ai-privacy-filter`). The change applies only to the current Linux shell and child processes or scripts that inherit its PATH. It is not enabled by default, does not edit shell startup files, and does not affect explicit executable paths. Disable it before invoking the original unfiltered CLI.

```powershell
.\windows\run.ps1 -Distro Ubuntu -Action check -Provider claude
.\windows\run.ps1 -Distro Ubuntu -Action status -Provider all
.\windows\run.ps1 -Distro Ubuntu -Action logs -Provider claude -ArgumentList @('--summary')
.\windows\run.ps1 -Distro Ubuntu -Action logs -Provider codex -ArgumentList @('--follow')
.\windows\run.ps1 -Distro Ubuntu -Action stop -Provider all
.\windows\run.ps1 -Distro Ubuntu -Action stop -Provider claude -ArgumentList @('SESSION_ID')
```

Stop commands terminate all matching protected CLI sessions, or only the specified session when a session ID is provided. Use the ID printed at launch or shown by the status command. Stop commands do not terminate ordinary Windows applications or all of WSL. Proxy block logs are stored in the Linux installation environment with process-safe rotation.

For nested calls to another provider from the WSL Linux shell, explicitly use `source ~/.local/share/ai-privacy-filter/enable-filter-path.sh --cross-provider`. For a single PowerShell launch, pass `-Action run -Provider claude -ArgumentList @('--privacy-cross-provider')`. This option combines the three ordinary API allowlists, broadening the provider boundary while keeping analytics and unlisted routes blocked.

## Limitations

- Native Windows CLIs and desktop applications are outside the filter's protection.
- bubblewrap may not work depending on the WSL2 kernel, distribution, and user namespace support. Do not attempt an unprotected launch if isolation fails.
- The filter aims to block HTTP(S) routes outside the allowlist and direct connections. It does not remove or block information included within normal model requests, provider-side retention, or organizational audit logs.
- WSL2 installation and launch still need verification on a real Windows system. The Windows PowerShell scripts and WSL2 execution path cannot be tested end to end on macOS.
