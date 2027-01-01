# AI Privacy Filter — CLI only

[한국어](../README.md) · [English](README.en.md) · [Deutsch](README.de.md) · [தமிழ்](README.ta.md)

A local HTTPS filter for Claude Code, OpenAI Codex, and Google Antigravity CLI. It denies requests by default and allows only the model and API routes needed for operation. Desktop and web apps are outside the protection scope.

**v1.9 on macOS:** The previous outer Seatbelt can conflict with Codex’s own sandbox, so it is replaced by a NIC-less Linux VM with the same HTTPS policy proxy. The VM allocates 4 GiB RAM, 2 vCPUs and a sparse 20 GiB disk. Share only intended projects; Linux and WSL2 retain bubblewrap.

[Mac VM guide](../macos_vm/README.md)

PATH activation also creates `claude0`, `codex0`, and `agy0`. These explicitly invoke the separately installed native CLI **without the privacy filter or VM**. Keep using `claude`, `codex`, and `agy` for protected work. Zero aliases refuse to launch from an existing protected parent; install the native CLI separately if needed.

## Supported operating systems

| OS | Isolation mechanism | Verification status |
|---|---|---|
| macOS (Apple Silicon) | NIC-less Linux VM | Replaces nested Seatbelt conflict; authenticated responses from all three CLIs, project sharing, loopback SSH and proxy denial verified |
| Linux | bubblewrap network namespace and private UNIX socket relay | Six concurrent proxy/isolation self-tests and synthetic nested calls passed on Arch Linux; live model conversations have not yet been verified |
| Windows | Linux CLIs running inside WSL2 | Ubuntu WSL2 install and isolation checks passed; user reported successful chats with all three CLIs (see initial sign-in limitations) |

Native Windows executables are not supported. See the [Windows installation guide](../windows/README.en.md) for the WSL2 approach. If network isolation or proxy checks fail, the launcher will not fall back to an unprotected CLI.

### Prerequisites

- Python 3.9+, curl, uv/uvx. The proxy uses uvx to prepare Python 3.12 and mitmproxy 12.3.2. Dependencies may be downloaded on first launch.
- macOS: Apple Silicon, Xcode tools with the Virtualization SDK, Python 3.12. [Mac VM guide and limitations](../macos_vm/README.md).
- Linux/WSL2: a recent version of bubblewrap (`bwrap`, with `--disable-userns` support) and a kernel that allows unprivileged user namespaces. Protected launch is also refused if the distribution's policy prevents this.
- Install the official CLI you want to use **on the target operating system** before using the filter; try signing in under protection first. Do not use Mac executables, authentication tokens, or sessions copied from another machine. Some authentication, sign-in, or update requests may be blocked in protected mode.

## Installation

Example for macOS with Homebrew:

```sh
brew install uv python@3.12
cd /path/to/ai-privacy-filter
bash install.sh --workspace-root "$HOME/projects"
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
agy-filtered
agy-filtered -c
```

The existing `antigravity-filtered` remains a compatibility alias with identical protection. `agy-filter-log` and `agy-filter-stop` are also available.

Try protected sign-in first. The two Claude connectivity GET routes are allowed by default without query or body in this version. Protected Codex Device Code sign-in did not complete in the Windows trial; ordinary sign-in followed by protected chat worked. See [first sign-in and troubleshooting](../windows/README.en.md#5-first-sign-in-and-troubleshooting).

The original launcher scripts are also available: `scripts/start-claude.sh`, `scripts/start-codex.sh`, and `scripts/start-antigravity.sh`. If you are outside the filter directory, run the scripts with an absolute path to preserve your current working directory. By default, the regular `claude`, `codex`, and `agy` commands remain unchanged and are not protected by the filter. You can explicitly opt in to routing these commands through the filter using the PATH wrappers below.

You can run the filtered commands above in an SSH or Herdr terminal as well. Official Claude Remote Control remains available only through a separate, explicit launcher: `scripts/start-claude-remote.sh [session name]`. Remote mode may synchronize session information with the server. Shared-server, cloud, and remote-control modes are not permitted in protected Codex or Antigravity sessions.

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

For shell startup files (`.zshrc`, `.bashrc`, etc.), add `--quiet` to suppress successful activation notices only, e.g. `source /absolute/path/to/ai-privacy-filter/enable-filter-path.sh --cross-provider --quiet`. Errors still appear; this option does not change the network policy or provider scope.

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
# Or use ./scripts/stop-filter.sh in the project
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
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m unittest discover -s windows -p test_launcher.py -v
python3 policy.py POST https://chatgpt.com/backend-api/wham/analytics-events/events
python3 policy.py POST https://api.openai.com/v1/responses
```

Network socket tests require loopback access. They do not send user data or credentials to external services. Run the Linux-specific integration tests in an environment where bubblewrap actually works.

## Distribution

`dist/ai-privacy-filter-cli-v1.8.zip` is a portable ZIP containing only explicitly selected project sources, tests, installation guides, and Windows wrappers. It excludes logs, runtime state, certificates, keys, user settings, and client executables. After extracting the ZIP on a target computer, install the official provider CLI and dependencies for that operating system separately.

References: [Claude Code configuration](https://code.claude.com/docs/en/env-vars), [OpenAI Codex configuration](https://learn.chatgpt.com/docs/config-file/config-advanced), [mitmproxy](https://docs.mitmproxy.org/stable/), [bubblewrap](https://github.com/containers/bubblewrap), [WSL installation](https://learn.microsoft.com/windows/wsl/install).

## MCP/plugin compatibility

Only reviewed, read-only GET routes are allowed for Claude organization plugin, skill, marketplace and MCP server listings; Codex installed, suggested and shared plugin catalogs; and Antigravity's official Google plugin JSON catalogs. Request bodies, protocol upgrades, unverified query parameters and opaque page tokens are blocked. External MCP tool calls require separate opt-in rules below. This does not allow Artifacts publishing, plugin package downloads/installation, remote sessions or telemetry. Local stdio MCP can work when it does not initiate separately blocked network traffic.

## MCP connection and discovery

Codex's official connector directory and metadata lookup, hosted MCP initialization, tool/resource/prompt listing, ping and transport cleanup are permitted within strict schemas. Actual `tools/call`, `resources/read`, prompt-body retrieval, uploads, Artifacts and arbitrary JSON-RPC remain blocked. Directory page tokens and app IDs must have been returned by the official server to that same proxy; only their hashes are temporarily held in memory, and neither request bodies nor raw metadata are logged. Claude and Antigravity local plugins and stdio MCP retain existing support. External MCP tools require individual review of the server and required action.

## Optional external MCP servers

The default remains deny-by-default. Local stdio MCP does not require an external rule; its network access is still constrained. For a remote MCP server you trust, configure its exact **HTTPS Streamable HTTP** URL in the actual CLI's MCP configuration, then:

**Register in the native CLI** (run just the line for your provider):

```sh
claude mcp add --transport http my-mcp https://mcp.example.org/mcp
codex mcp add my-mcp --url https://mcp.example.org/mcp
agy mcp add --type http my-mcp https://mcp.example.org/mcp
```

This is not a hard security boundary against an untrusted local process running as your user: it could modify the rule file for future sessions. Do not put tokens in filter rules. If `agy` is not on PATH, use your installed executable or the project’s local `vendor/agy`.

```sh
ai-privacy-filter mcp add https://mcp.example.org/mcp --tool search --tool lookup
ai-privacy-filter mcp list
ai-privacy-filter mcp test https://mcp.example.org/mcp --tool search
ai-privacy-filter mcp test https://mcp.example.org/mcp --tool upload  # blocked
ai-privacy-filter logs claude --summary # or codex / antigravity
ai-privacy-filter mcp remove https://mcp.example.org/mcp --tool lookup
ai-privacy-filter mcp remove https://mcp.example.org/mcp
```

Replace the example URL and exact tool names with your trusted server's values. `add` without `--tool` enables only narrow initialization and catalog discovery (no tool execution). `test` is offline and does not contact the server or prove compatibility. Review sanitized blocked logs to identify endpoints; never copy credentials, query strings or private data into rules. The private rule file is `~/.ai-privacy-filter-rules/mcp.json`; never distribute it. Rules apply across the three providers (including nested/cross-provider launches) and are snapshotted when each top-level protected session starts. Stop/restart existing sessions after any edit, especially revocations.

**Warning:** approved tool calls send their arguments to the chosen external server. The tool may read or change remote data and is only as trustworthy as that server. A tool-name allowlist does not sanitize arguments or responses. Exact HTTPS paths only, no wildcard, IP, private network, query, redirect allowance, or built-in vendor domain. Vendor-hosted tool execution and telemetry remain blocked. OAuth discovery/login, legacy SSE transports, resource reads, prompts/get, arbitrary MCP methods, pagination and richer capability negotiation are not supported. The client must support the proxy and already have usable authentication; authentication headers are not logged or saved by this filter. Some clients/servers will not work under these restrictions.

## Manual approval for additional HTTPS routes

Run `mcp add/remove` or `route add/remove` yourself in a separate normal interactive terminal. Review the exact URL, tool/method and warning, then type `APPROVE`. Noninteractive and protected-agent changes are refused; no `--yes` exists. An agent may suggest a command but cannot approve it. `list` and `test` remain read-only and offline. Restart all existing sessions after changes. Rules are shared across providers, including nested calls.

If narrow MCP rules are insufficient, first review sanitized blocked logs and official documentation. An exact route override allows arbitrary headers and up to 1 MiB of request body to that route, even if normally blocked as telemetry. This is a high-risk exception, not a privacy guarantee. Example addresses:

```sh
ai-privacy-filter route add POST https://mcp.example.org/required-endpoint
ai-privacy-filter route add GET https://mcp.example.org/required-callback --allow-query
ai-privacy-filter route list
ai-privacy-filter route test POST https://mcp.example.org/required-endpoint
ai-privacy-filter route remove POST https://mcp.example.org/required-endpoint
```

Queries are denied by default. `--allow-query` explicitly permits any bounded query on that exact method/path, potentially carrying secrets. Query values are not stored or logged. No wildcard, private network, direct connection, raw TCP/UDP or WebSocket upgrade. Approved SSE responses can stream; full OAuth/legacy SSE workflows are not guaranteed. Approve each required route separately after review. CLI remote/cloud restrictions are unchanged. `~/.ai-privacy-filter-rules/routes.json` is private, defaults empty, and is never distributed.

Each session uses a fixed snapshot. The macOS VM separates host proxy rules from the guest; Linux read-only mounts protect configuration and rule snapshots. The approved API payload is not inspected for sensitive content; same-user host processes are outside the protection boundary.

Upgrade note: previous v1.6 `~/.config/ai-privacy-filter/mcp.json` is left intact but not loaded. Review and re-approve any desired rules via `mcp add`; the direct-home directory avoids a writable intermediate config parent. On Linux a writable ancestor or alternate filesystem alias, pre-existing hardlink, or host IPC can weaken protections; do not treat the guard as a hostile-code sandbox.

## Project layout and upgrading to v1.8

Python code lives in `src/ai_privacy_filter/`, tests in `tests/`, launch/maintenance scripts in `scripts/`, language documentation in `docs/`, and Windows wrappers in `windows/`. The root retains the README, pyproject.toml, installer and compatibility PATH/launcher files. Installed command names and the root `enable-filter-path.sh` / `disable-filter-path.sh` are unchanged. Use `python3 scripts/filter_cli.py --help` or `./install.sh` directly from the source tree. Change direct script paths to `scripts/start-*.sh`, `scripts/stop-*.sh` and `scripts/show-*-log.sh`.

Extract v1.8 into a separate directory. Review a dry run first, close all protected sessions manually, then apply:

```sh
python3 /path/to/new/scripts/migrate-layout.py ~/llm-workspace/ai-privacy-filter
python3 /path/to/new/scripts/migrate-layout.py ~/llm-workspace/ai-privacy-filter --apply
```

Migration backs up and removes only verified v1.7 sources, refuses unknown conflicting edits, and never stops an active session. Logs, runtime, vendor executables, user rules and working directories remain in place. Only known same-project installation symlinks are updated. Keep the reported private backup. Re-source the root enable script in existing shells; add `--no-links` for repository-only migration. WSL2: use `windows/install.ps1 -Migrate` to upgrade a verified v1.7 installation.
