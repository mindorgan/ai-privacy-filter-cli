# AI Privacy Filter — CLI only

[한국어](README.md) · [English](README.en.md) · [Deutsch](README.de.md) · [தமிழ்](README.ta.md)

A local HTTPS filter for Claude Code, OpenAI Codex, and Google Antigravity CLI. It denies requests by default and allows only the model and API routes needed for operation. Desktop GUI applications and browser extensions are no longer included.

## Supported operating systems

| OS | Isolation mechanism | Verification status |
|---|---|---|
| macOS | Per-process `sandbox-exec` | Local proxy and direct TCP/UDP blocking tests passed; six concurrent self-checks and synthetic nested CLI launches passed |
| Linux | bubblewrap network namespace and private UNIX socket relay | Six concurrent proxy/isolation self-tests and synthetic nested calls passed on Arch Linux; live model conversations have not yet been verified |
| Windows | Linux CLIs running inside WSL2 | PowerShell wrapper and argument handling tested; actual WSL2 testing still required |

Native Windows executables are not supported. See the [Windows installation guide](windows/README.en.md) for the WSL2 approach. If network isolation or proxy checks fail, the launcher will not fall back to an unprotected CLI.

### Prerequisites

- Python 3.9+, curl, uv/uvx. The proxy uses uvx to prepare Python 3.12 and mitmproxy 12.3.2. Dependencies may be downloaded on first launch.
- macOS: `sandbox-exec` (provided by the OS; launch is refused if it is removed or does not work).
- Linux/WSL2: a recent version of bubblewrap (`bwrap`, with `--disable-userns` support) and a kernel that allows unprivileged user namespaces. Protected launch is also refused if the distribution's policy prevents this.
- Install the official CLI you want to use **on the target operating system** and sign in beforehand. Do not use Mac executables, authentication tokens, or sessions copied from another machine. Some authentication, sign-in, or update requests may be blocked in protected mode.

## Installation

Example for macOS with Homebrew:

```sh
brew install uv python@3.12
cd /path/to/ai-privacy-filter
./install.sh
```

Example for Ubuntu/Debian:

```sh
sudo apt-get update
sudo apt-get install python3 python3-venv curl ca-certificates bubblewrap
# See the official uv installation guide
cd /path/to/ai-privacy-filter
chmod +x install.sh
./install.sh
```

Example for Arch Linux:

```sh
sudo pacman -Syu --needed python curl bubblewrap uv
cd /path/to/ai-privacy-filter
chmod +x install.sh
./install.sh --check
```

This command may upgrade your entire system. Run it only when you are ready to update, and reboot before starting GPU jobs if a kernel or driver update requires it. If your distribution does not provide uv, install it using the official guide: https://docs.astral.sh/uv/getting-started/installation/

The installer uses the project's current location and creates CLI-only links in `~/.local/bin`. It does not overwrite other executables or modify your shell or system settings. Add `$HOME/.local/bin` to PATH if necessary. Keep the project in the same location after installation. Before upgrading, exit all existing protected CLI sessions. New sessions use a fresh policy snapshot; upgrading does not change the policy of a running session. Running `./install.sh --check` also runs network checks for all three providers.

### Pre-launch checks

```sh
ai-privacy-filter check claude
ai-privacy-filter check codex
ai-privacy-filter check antigravity
```

These checks require neither a model account nor a live conversation. They verify separate network isolation, direct TCP/UDP blocking, access to the local proxy, and HTTP 403 responses from the filter for unknown HTTPS destinations and known analytics routes. **The checks must also pass on every protected launch before the model CLI can start.** Test block entries may appear in the logs; they do not represent actual transmission attempts by the app.

### Usage

From your chosen project directory:

```sh
claude-filtered
claude-filtered --resume
codex-filtered
codex-filtered resume --last
antigravity-filtered
antigravity-filtered -c
```

The original launcher scripts are also available: `start-claude.sh`, `start-codex.sh`, and `start-antigravity.sh`. If you are outside the filter directory, run the scripts with an absolute path to preserve your current working directory. By default, the regular `claude`, `codex`, and `agy` commands remain unchanged and are not protected by the filter. You can explicitly opt in to routing these commands through the filter using the PATH wrappers below.

You can run the filtered commands above in an SSH or Herdr terminal as well. Official Claude Remote Control remains available only through a separate, explicit launcher: `start-claude-remote.sh [session name]`. Remote mode may synchronize session information with the server. Shared-server, cloud, and remote-control modes are not permitted in protected Codex or Antigravity sessions.

### Optional: filter ordinary CLI commands in the current shell

If you want existing scripts or interactive commands to use the protected CLI by default, opt in for the current shell:

```sh
source /absolute/path/to/ai-privacy-filter/enable-filter-path.sh
claude
codex
agy
```

The wrapper directory is added to PATH for that shell and child processes or scripts that inherit it. Shell startup files are not changed, and the feature is not enabled by default. Calls using absolute executable paths or a different PATH are not affected.

To restore the original commands in the current shell, disable the wrappers first:

```sh
source /absolute/path/to/ai-privacy-filter/disable-filter-path.sh
```

If an existing shell alias or function shadows a wrapper, activation is refused and the prior PATH is restored. Remove the conflicting alias/function first. Nested calls to the same provider through a Bash or Zsh subprocess reuse the verified parent session proxy and CA. They lose network access when the parent stops. Nested calls to another provider are rejected in the default provider-isolated mode.

Only if you need cross-provider terminal calls (for example Claude starting Codex), opt in:

```sh
source /absolute/path/to/ai-privacy-filter/enable-filter-path.sh --cross-provider
claude
# Or for a single launch:
claude-filtered --privacy-cross-provider
```

In scripts that already have positional arguments, explicitly source with `--isolated` to select the default mode, or source the disable script with `--` to disable.

This mode combines the three providers' ordinary API allowlists inside one parent session. Known analytics and unlisted routes remain blocked, but the per-provider network boundary becomes broader. Use the default mode when minimizing access is more important. This mode cannot be combined with protected Remote Control.

### Concurrent sessions, status, stopping, and logs

You can run multiple protected sessions of the same provider or different providers at once. Each session uses an independent ephemeral localhost proxy port, temporary certificate, and policy snapshot. This avoids reserving one fixed port per provider, but resource consumption increases with the number of sessions. At launch, the filter prints the session ID; you can also list active sessions by provider or across all providers:

```sh
ai-privacy-filter status
ai-privacy-filter status claude
ai-privacy-filter status all
```

```sh
# Sessions are automatically cleaned up when the CLI exits or Ctrl+C is pressed
# Stop all matching protected sessions
ai-privacy-filter stop claude
ai-privacy-filter stop codex
ai-privacy-filter stop antigravity
ai-privacy-filter stop all
# Stop a single protected session by its printed ID
ai-privacy-filter stop claude SESSION_ID
# Or use ./stop-filter.sh in the project
ai-privacy-filter logs claude --summary
ai-privacy-filter logs codex --follow
ai-privacy-filter logs antigravity -n 100
```

The original `show-*-log.sh` and `stop-*.sh` shortcuts are also retained. Stopping a provider stops all matching protected sessions unless you specify a session ID. Stop commands terminate only protected sessions launched by this project, not regular applications or other terminals.

The proxy uses a temporary, per-session certificate only within the application's environment. It does not modify the system certificate store, global proxy, or firewall. If the proxy fails, the corresponding CLI is terminated. Upstream TLS server certificate verification remains enabled. Block logs are local JSONL files readable only by the user, with process-safe rotation at 1 MiB and up to four files. Only the timestamp, HTTP method, hostname, sanitized path, and block reason are stored; request and response bodies, headers, cookies, authentication tokens, and query strings are not logged.

## Scope and limitations

- Only exact API hostnames, HTTPS port 443, approved methods, and complete paths are allowed. GET requests for Claude and Codex organization-managed settings are permitted so that security and permission policies can be applied; these are distinct from remote-control and analytics transmission routes. For self-hosted organization-managed settings, check with your administrator and review the exact HTTPS retrieval route before allowing it. Unlisted routes and known analytics, event, and metrics requests are blocked.
- URL filtering **cannot distinguish unwanted data embedded in an otherwise allowed model request**. It does not block service-side storage, organizational Compliance APIs or administrator access, or context carried within the same request.
- Network isolation is not a security sandbox that prevents arbitrary malicious code running with the same user's privileges from accessing other host IPC mechanisms, files, or OS brokers. Linux shares portions of the host filesystem to preserve ordinary access to project files, so take care with other host IPC mechanisms such as Docker sockets. On WSL2, Windows executable interoperability (interop) must be disabled.
- Sign-in, updates, MCP, and external network tools that require routes outside the normal API allowlist may fail. Do not respond by allowing entire domains or arbitrary HTTP paths. Test new versions with actual synthetic requests.
- Before running the model in the protected CLI, confirm that the official provider CLI is installed and authenticated, and that the operating system is supported. The existing `vendor/agy` on Mac is a locally verified executable, but is not included in the source package for other computers.

## Development and verification

```sh
python3 -m unittest -v test_policy test_claude_remote_policy test_filter_cli test_linux_guard test_path_shims test_block_log
python3 policy.py POST https://chatgpt.com/backend-api/wham/analytics-events/events
python3 policy.py POST https://api.openai.com/v1/responses
```

Network socket tests require loopback access. They do not send user data or credentials to external services. Run the Linux-specific integration tests in an environment where bubblewrap actually works.

## Distribution

`dist/ai-privacy-filter-cli-v1.5.zip` is a portable ZIP containing only explicitly selected project sources, tests, installation guides, and Windows wrappers. It excludes logs, runtime state, certificates, keys, user settings, and client executables. After extracting the ZIP on a target computer, install the official provider CLI and dependencies for that operating system separately.

References: [Claude Code configuration](https://code.claude.com/docs/en/env-vars), [OpenAI Codex configuration](https://learn.chatgpt.com/docs/config-file/config-advanced), [mitmproxy](https://docs.mitmproxy.org/stable/), [bubblewrap](https://github.com/containers/bubblewrap), [WSL installation](https://learn.microsoft.com/windows/wsl/install).

## MCP/plugin compatibility (v1.4)

Only reviewed, read-only GET routes are allowed for Claude organization plugin, skill, marketplace and MCP server listings; Codex installed, suggested and shared plugin catalogs; and Antigravity's official Google plugin JSON catalogs. Request bodies, protocol upgrades, unverified query parameters and opaque page tokens are blocked. This does not allow external MCP tool RPCs, Artifacts publishing, plugin package downloads/installation, remote sessions or telemetry. Local stdio MCP can work when it does not initiate separately blocked network traffic.

## MCP connection and discovery (v1.5)

Codex's official connector directory and metadata lookup, hosted MCP initialization, tool/resource/prompt listing, ping and transport cleanup are permitted within strict schemas. Actual `tools/call`, `resources/read`, prompt-body retrieval, uploads, Artifacts and arbitrary JSON-RPC remain blocked. Directory page tokens and app IDs must have been returned by the official server to that same proxy; only their hashes are temporarily held in memory, and neither request bodies nor raw metadata are logged. Claude and Antigravity local plugins and stdio MCP retain existing support. External MCP tools require individual review of the server and required action.
