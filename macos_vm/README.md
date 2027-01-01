# macOS backend: NIC-less Linux VM (v1.9)

The default Apple Silicon macOS backend replaces the previous outer
Seatbelt (`sandbox-exec`) network wrapper. Codex's own Seatbelt setup
could fail inside the outer sandbox with `sandbox_apply: Operation not
permitted`. In the new backend the CLIs run in Linux, with their native
Linux tool sandboxes still available. The VM uses Apple's Virtualization
framework with **no external network interface**. A fixed VSOCK
connection carries traffic to the same default-deny HTTPS policy proxy
on the Mac. No macOS PF changes, privileged helper, paid developer
account, or global network proxy are required.

This is an experimental, source-only backend for Apple Silicon; Intel
Macs are not supported. Tested on an Apple Silicon Mac: authenticated
Codex, Claude and Antigravity each returned a synthetic response in the
original VM prototype; the integrated source is independently tested
without copying those credentials. Normal model/API traffic necessarily
reaches its provider. The filter is not a guarantee against disclosure
on a permitted model/API route.

## Install

Install a current Xcode toolchain (or compatible Apple command-line
tools with the Virtualization SDK), Homebrew Python 3.12, uv, and curl.
Choose the parent folder of your project directories; it is not
hardcoded to a specific name or user's computer.

```sh
brew install uv python@3.12
cd /path/to/ai-privacy-filter
bash install.sh --workspace-root "$HOME/projects"
```

If omitted on first interactive install, the script asks for a folder.
The chosen root's eligible direct child folders are shared **read/write**
in one VM. Only real, non-hidden directories are included; the filter
installation and filter infrastructure are excluded. Choose a dedicated
project parent directory, never your home, system directories, or an
entire drive. The guest uses the same project-root basename and relative
project paths where possible. Host paths outside the configured root
require explicit additional sharing.

The installer downloads and verifies pinned official Alpine, Ubuntu,
Codex, Claude, Antigravity and Herdr artifacts; prepares the pinned
HTTPS proxy; builds the VM runner; and initializes a new persistent
sparse disk once. It does not copy existing host account tokens or
runtime state. Installation requires network access on the host; the
guest cannot download arbitrary updates.

First sign in to the three CLIs as needed, one at a time, with the VM
stopped (`ai-privacy-filter stop all`):

```sh
./macos_vm/login-claude.command
./macos_vm/login-codex.command
./macos_vm/login-agy.command
```

The temporary provider-specific TLS tunnel is manually approved,
does not mount projects, and closes at the end of authentication.
Credentials remain on the private guest disk. Never paste OAuth codes
or tokens into chat.

## Use

```sh
cd "$HOME/projects/my-project"
claude-filtered --resume
codex-filtered
agy-filtered
source /path/to/ai-privacy-filter/enable-filter-path.sh --cross-provider
claude
codex
agy
```

PATH activation also creates `claude0`, `codex0`, and `agy0`, which invoke a separately installed host CLI without the filter. They refuse protected-parent execution.

The first CLI starts the shared normal-policy VM; others reuse it.
Arguments pass through. An active VM is not switched silently. All
three providers' allowed API routes can be reached inside the VM;
the Linux/WSL per-provider isolation flag does not create separate
Mac VMs. Protected agent children cannot automatically broaden
network policy. The legacy macOS native backend is not a fallback.
Desktop app bundled executables and native Windows binaries are
not protected.

Use the existing management commands:

```sh
ai-privacy-filter check claude
ai-privacy-filter status
ai-privacy-filter logs claude --summary  # shared VM log, all providers
ai-privacy-filter stop all               # ends all VM sessions
```

A locally pinned SSH key is used for loopback-only access to the guest;
there are no public SSH ports. Forwarding and password authentication
are disabled. Herdr can run inside the guest:

```sh
./macos_vm/vm-ssh.sh
./macos_vm/vm-herdr.sh
```

To change or add folders (finish sessions and stop/restart after changes):

```sh
./macos_vm/bin/aipf-vm-share root "$HOME/new-project-parent"
./macos_vm/bin/aipf-vm-share add "$HOME/other-project"
./macos_vm/bin/aipf-vm-share add "$HOME/references" --read-only
./macos_vm/bin/aipf-vm-share list
./macos_vm/bin/aipf-vm-share remove "$HOME/references"
```

Extra directories appear under stable `/mnt/host-extra/share-...`
guest paths. Launching from a Mac subdirectory automatically selects its
corresponding mounted guest directory. New first-level projects need
a restart. Use `--vm-no-share` (before CLI flags) for guest-only work, or
`--vm-project PATH --vm-write` for an explicitly selected single
project. Omit `--vm-write` for read-only. `--vm-host-approvals` imports
existing explicit MCP/route approvals into the new VM's host proxy
snapshot; no new approvals are granted by default.

## Costs and limits

- VM: 2 virtual CPUs, 4 GiB allocated RAM, sparse 20 GiB disk; physical
  allocation grows with downloaded programs and guest sessions.
- Same VM guests can access all shared projects subject to their native
  tool sandbox. Do not share keys, credentials, private home folders,
  the filter itself, or other trusted host execution infrastructure.
- Portable selected preferences and user instruction/skill descriptions
  are projected at boot, not synchronized bidirectionally. Guest
  credentials, conversation databases and histories remain private
  guest state. Host MCP executables, hooks, arbitrary environment
  variables, auth, and remote-control configuration are not copied.
- Models may send anything in an approved API payload. Unsupported
  server-side telemetry, allowed-route data, a compromised host,
  local same-user software and untrusted project scripts cannot be
  comprehensively protected by this design.
- The VM does not expose other host services (SSH to arbitrary servers,
  Docker, browser, clipboard, GPU, GUI apps). Some normal tools or
  plugin operations may require explicit narrowly scoped approvals or
  are unsupported. Host filesystem metadata/performance differs from
  native macOS.
- OpenSSH loopback access and pinned key do not authenticate another
  machine or expose a mobile endpoint. Use existing trusted remote
  access to the Mac separately; no port is opened externally.

For updates, exit the CLI sessions, stop this VM, then rerun the
installer from the same source checkout. Do not remove
`macos_vm/build/persistent/data.img` if you need guest history or auth.
The source ZIP deliberately excludes all downloaded assets, keys,
credentials, logs, rule files and VM state. Do not redistribute a
live checkout containing runtime directories.
