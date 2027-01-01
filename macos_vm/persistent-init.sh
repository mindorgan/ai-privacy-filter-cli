#!/bin/sh
set -eu
chmod 755 /
/bin/busybox --install -s /bin 2>/dev/null || true
mkdir -p /proc /sys /dev /tmp /mnt/modloop /mnt/control /data /run /var/run
mount -t proc proc /proc
mount -t sysfs sys /sys
mount -t devtmpfs devtmpfs /dev
mkdir -p /dev/pts
mount -t devpts devpts /dev/pts -o gid=5,mode=620,ptmxmode=666
ip link set lo up
[ -d /lib/modules ] || ln -s /usr/lib/modules /lib/modules
modprobe virtio_blk
modprobe squashfs
mount -o ro -t squashfs /dev/vda /mnt/modloop
mount --bind /mnt/modloop/modules /lib/modules
modprobe ext4
modprobe vmw_vsock_virtio_transport
modprobe virtiofs
mount -t virtiofs -o ro aipfcontrol /mnt/control
[ "$(ls /sys/class/net)" = lo ] || { echo "FAIL unexpected network interface"; poweroff -f; }
apk add --no-network --force-non-repository /pkgs/*.apk
if grep -qw aipf_init=1 /proc/cmdline; then
  if blkid /dev/vdb | grep -q 'TYPE='; then
    echo "FAIL refuse to initialize a non-empty disk"; poweroff -f
  fi
  mkfs.ext4 -q -m 0 -L AIPFDATA /dev/vdb
fi
mount -t ext4 /dev/vdb /data
if [ ! -f /data/.aipf-initialized ]; then
  grep -qw aipf_init=1 /proc/cmdline || { echo "FAIL missing data marker"; poweroff -f; }
  mkdir -p /data/home /data/tools/codex /data/tools/bin /data/sshd
  chmod 700 /data/sshd
  tar -xzf /mnt/control/codex-package.tar.gz -C /data/tools/codex
  ln -s ../codex/bin/codex /data/tools/bin/codex
  if [ -f /mnt/control/claude-musl.tgz ]; then
    mkdir -p /data/tools/claude; tar -xzf /mnt/control/claude-musl.tgz -C /data/tools/claude
    if [ -x /data/tools/claude/package/claude ]; then ln -s ../claude/package/claude /data/tools/bin/claude; fi
  fi
  if [ -f /mnt/control/herdr-linux.tar.gz ]; then
    mkdir -p /data/tools/herdr; tar -xzf /mnt/control/herdr-linux.tar.gz -C /data/tools/herdr
    hcfile="$(find /data/tools/herdr -type f -name herdr-core | head -1)"
    if [ -n "$hcfile" ]; then ln -s "$hcfile" /data/tools/bin/hc; fi
  fi
  ssh-keygen -q -t ed25519 -N '' -f /data/sshd/ssh_host_ed25519_key
  touch /data/.aipf-initialized
fi
# Add verified glibc userland and Agy to the existing isolated disk without
# modifying the Alpine shell or reformatting any existing data.
if [ -f /mnt/control/ubuntu-base-26.04.1-base-arm64.tar.gz ] && [ -f /mnt/control/agy-linux-arm64.tar.gz ] && [ ! -e /data/tools/.glibc-ready ]; then
  mkdir -p /data/tools/ubuntu /data/tools/agy
  tar -xzf /mnt/control/ubuntu-base-26.04.1-base-arm64.tar.gz -C /data/tools/ubuntu
  tar -xzf /mnt/control/agy-linux-arm64.tar.gz -C /data/tools/agy
  mkdir -p /data/tools/ubuntu/data/home /data/tools/ubuntu/data/tools /data/tools/ubuntu/etc/aipf /data/tools/ubuntu/workspace /data/tools/ubuntu/dev /data/tools/ubuntu/proc /data/tools/ubuntu/tmp /data/tools/ubuntu/run
  chmod 755 /data/tools/ubuntu
  chmod 755 /data/tools/agy/antigravity
  touch /data/tools/.glibc-ready
fi
if grep -qw aipf_project=1 /proc/cmdline; then
  mkdir -p /workspace
  if grep -qw aipf_rw=1 /proc/cmdline; then
    mount -t virtiofs aipfproject /workspace
  else
    mount -t virtiofs -o ro aipfproject /workspace
  fi
  echo "GUEST: exactly one explicitly selected project share mounted at /workspace"
fi
if grep -qw aipf_tree=1 /proc/cmdline; then
  # Never follow a persistent guest symlink when root mounts the project tree.
  tree_name="$(cat /mnt/control/tree-name)"
  case "$tree_name" in ""|.*|*/*) echo "FAIL invalid tree name"; poweroff -f;; esac
  tree_mount="/data/home/$tree_name"
  [ ! -L /data/home ] && [ ! -L "$tree_mount" ] || { echo "FAIL unsafe workspace mountpoint"; poweroff -f; }
  mkdir -p "$tree_mount"
  mount -t virtiofs aipftree "$tree_mount"
  echo "GUEST: curated project tree mounted"
  if grep -qw aipf_extra=1 /proc/cmdline; then
    mkdir -p /mnt/host-extra
    mount -t virtiofs aipfextra /mnt/host-extra
    echo "GUEST: explicit extra paths mounted"
  fi
fi
adduser -D -H -u 1000 -h /data/home -s /bin/bash agent
passwd -d agent >/dev/null
mkdir -p /data/home/.ssh /data/home/workspace /run/user/1000
chown 1000:1000 /run/user/1000
chmod 700 /run/user/1000
if [ -x /data/tools/bin/hc ] && [ ! -e /data/tools/bin/herdr-core ]; then ln -s hc /data/tools/bin/herdr-core; fi
chown 1000:1000 /data/home /data/home/.ssh /data/home/workspace
chmod 700 /data/home /data/home/.ssh
install -m 600 -o 1000 -g 1000 /mnt/control/id_ed25519.pub /data/home/.ssh/authorized_keys
mkdir -p /etc/aipf /etc/ssh /run/sshd /usr/local/bin
if grep -qw aipf_tree=1 /proc/cmdline; then printf "%s\n" "$tree_mount" >/etc/aipf/tree-mount; fi
cp /mnt/control/proxy-ca.pem /etc/aipf/proxy-ca.pem
chmod 644 /etc/aipf/proxy-ca.pem
cat /etc/ssl/certs/ca-certificates.crt /etc/aipf/proxy-ca.pem >/etc/aipf/ca-bundle.pem
chmod 644 /etc/aipf/ca-bundle.pem
if [ -d /mnt/control/portable-preferences ]; then
  mkdir -p /etc/aipf/preferences
  cp -R /mnt/control/portable-preferences/. /etc/aipf/preferences/
  chmod -R a+rX /etc/aipf/preferences
  # Link only absent docs/skill directories. Existing VM preferences and
  # credentials are never replaced. Do these changes as the guest agent.
  su -s /bin/sh agent -c '
    set -e
    for provider in claude codex agy; do
      case "$provider" in
        claude) target="$HOME/.claude"; doc=CLAUDE.md ;;
        codex) target="$HOME/.codex"; doc=AGENTS.md ;;
        agy) target="$HOME/.gemini/config"; doc=none ;;
      esac
      mkdir -p "$target/skills"
      if [ -f "/etc/aipf/preferences/$provider/$doc" ] && [ ! -e "$target/$doc" ] && [ ! -L "$target/$doc" ]; then
        ln -s "/etc/aipf/preferences/$provider/$doc" "$target/$doc"
      fi
      for source in /etc/aipf/preferences/"$provider"/skills/*; do
        [ -d "$source" ] || continue
        name=${source##*/}
        if [ ! -e "$target/skills/$name" ] && [ ! -L "$target/skills/$name" ]; then
          ln -s "$source" "$target/skills/$name"
        fi
      done
    done
  '
  echo "GUEST: portable preference snapshot available (no credentials)"
fi
if [ -e /data/tools/.glibc-ready ]; then
  if [ -f /mnt/control/claude-glibc.tgz ] && [ ! -e /data/tools/.claude-glibc-ready ]; then
    mkdir -p /data/tools/claude-glibc
    tar -xzf /mnt/control/claude-glibc.tgz -C /data/tools/claude-glibc
    touch /data/tools/.claude-glibc-ready
  fi
  if [ -e /data/tools/.claude-glibc-ready ]; then
    cat >/data/tools/bin/.claude-wrapper <<'CLAUDESELECT'
#!/bin/sh
if grep -q '^ID=ubuntu$' /etc/os-release; then
  exec /data/tools/claude-glibc/package/claude "$@"
fi
exec /data/tools/claude/package/claude "$@"
CLAUDESELECT
    chmod 755 /data/tools/bin/.claude-wrapper
    mv -f /data/tools/bin/.claude-wrapper /data/tools/bin/claude
  fi
  mkdir -p /data/tools/ubuntu/run/user/1000 /data/tools/ubuntu/mnt/host-extra
  cat >/usr/local/bin/aipf-glibc <<'GLIBC'
#!/bin/bash
set -euo pipefail
root=/data/tools/ubuntu
p=(--unshare-user --uid "$(id -u)" --gid "$(id -g)" --unshare-pid --die-with-parent
   --ro-bind "$root" / --dev /dev --proc /proc
   --bind /data/home /data/home --ro-bind /data/tools /data/tools
   --ro-bind /etc/aipf /etc/aipf --tmpfs /tmp
   --bind /run/user/1000 /run/user/1000
   --ro-bind /etc/passwd /etc/passwd --ro-bind /etc/group /etc/group)
if mountpoint -q /workspace 2>/dev/null; then
  if grep -qw aipf_rw=1 /proc/cmdline; then p+=(--bind /workspace /workspace); else p+=(--ro-bind /workspace /workspace); fi
fi
if [ -r /etc/aipf/tree-mount ]; then
  tree_mount="$(cat /etc/aipf/tree-mount)"
  if mountpoint -q "$tree_mount"; then p+=(--bind "$tree_mount" "$tree_mount"); fi
fi
if mountpoint -q /mnt/host-extra; then
  p+=(--bind /mnt/host-extra /mnt/host-extra)
fi
cwd="$PWD"; case "$cwd" in /workspace|/workspace/*|/data/home|/data/home/*|/mnt/host-extra|/mnt/host-extra/*) ;; *) cwd=/data/home;; esac
exec /usr/bin/bwrap "${p[@]}" --chdir "$cwd" --setenv HOME /data/home -- "$@"
GLIBC
  cat >/usr/local/bin/agy <<'AGY'
#!/bin/bash
exec /usr/local/bin/aipf-glibc /data/tools/agy/antigravity "$@"
AGY
  chmod 755 /usr/local/bin/aipf-glibc /usr/local/bin/agy
  # Same invocation works inside or outside the glibc userland.
  cat >/data/tools/bin/agy <<'AGYWRAP'
#!/bin/bash
if [ "${0##*/}" = agy-filtered ] || [ "${0##*/}" = antigravity-filtered ]; then
  if [ -r /etc/aipf/preferences/agy.json ]; then
    custom=0
    for arg in "$@"; do case "$arg" in --settings|--settings=*) custom=1;; esac; done
    [ "$custom" = 1 ] || set -- --settings /etc/aipf/preferences/agy.json "$@"
  fi
  set -- --no-server "$@"
fi
if grep -q '^ID=ubuntu$' /etc/os-release; then
  exec /data/tools/agy/antigravity "$@"
fi
exec /usr/local/bin/aipf-glibc /data/tools/agy/antigravity "$@"
AGYWRAP
  chmod 755 /data/tools/bin/agy
  ln -sf agy /data/tools/bin/agy-filtered
  ln -sf agy /data/tools/bin/antigravity-filtered
fi
cat >/data/tools/bin/codex-filtered <<'CODEXF'
#!/bin/bash
opts=()
if [ -r /etc/aipf/preferences/codex-options.txt ]; then
  while IFS= read -r setting; do [ -n "$setting" ] && opts+=(-c "$setting"); done </etc/aipf/preferences/codex-options.txt
fi
if [ "${AIPF_VM_READ_ONLY:-}" = 1 ]; then opts+=(-c 'sandbox_mode="read-only"'); fi
exec /data/tools/codex/bin/codex -c analytics.enabled=false "${opts[@]}" "$@"
CODEXF
cat >/data/tools/bin/claude-filtered <<'CLAUDEF'
#!/bin/sh
export CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 DISABLE_TELEMETRY=1 DISABLE_ERROR_REPORTING=1 DISABLE_UPDATES=1
if [ -r /etc/aipf/preferences/claude.json ]; then
  custom=0
  for arg in "$@"; do case "$arg" in --settings|--settings=*) custom=1;; esac; done
  [ "$custom" = 1 ] || set -- --settings /etc/aipf/preferences/claude.json "$@"
fi
exec /data/tools/bin/claude "$@"
CLAUDEF
chmod 755 /data/tools/bin/codex-filtered /data/tools/bin/claude-filtered
cat >/etc/profile.d/aipf.sh <<'ENV'
export PATH="/data/tools/bin:$PATH"
export XDG_RUNTIME_DIR=/run/user/1000
export HTTP_PROXY=http://127.0.0.1:39145 HTTPS_PROXY=http://127.0.0.1:39145 ALL_PROXY=http://127.0.0.1:39145
export http_proxy="$HTTP_PROXY" https_proxy="$HTTPS_PROXY" all_proxy="$ALL_PROXY"
export DO_NOT_TRACK=1 HERDR_TELEMETRY=0
export CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 DISABLE_TELEMETRY=1 DISABLE_ERROR_REPORTING=1 DISABLE_UPDATES=1
export NO_PROXY= no_proxy= SSL_CERT_FILE=/etc/aipf/ca-bundle.pem CODEX_CA_CERTIFICATE=/etc/aipf/ca-bundle.pem NODE_EXTRA_CA_CERTS=/etc/aipf/ca-bundle.pem REQUESTS_CA_BUNDLE=/etc/aipf/ca-bundle.pem CURL_CA_BUNDLE=/etc/aipf/ca-bundle.pem
ENV
cat >/etc/ssh/sshd_config <<'SSHD'
ListenAddress 127.0.0.1
Port 2222
LogLevel VERBOSE
HostKey /data/sshd/ssh_host_ed25519_key
AuthorizedKeysFile .ssh/authorized_keys
AllowUsers agent
AuthenticationMethods publickey
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitEmptyPasswords no
PermitRootLogin no
AllowTcpForwarding no
AllowAgentForwarding no
PermitTunnel no
X11Forwarding no
PermitUserEnvironment no
DisableForwarding yes
AllowStreamLocalForwarding no
GatewayPorts no
PermitOpen none
PermitListen none
MaxAuthTries 2
MaxSessions 8
LoginGraceTime 15
MaxStartups 3:50:10
SetEnv PATH=/data/tools/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin XDG_RUNTIME_DIR=/run/user/1000 HTTP_PROXY=http://127.0.0.1:39145 HTTPS_PROXY=http://127.0.0.1:39145 ALL_PROXY=http://127.0.0.1:39145 http_proxy=http://127.0.0.1:39145 https_proxy=http://127.0.0.1:39145 all_proxy=http://127.0.0.1:39145 SSL_CERT_FILE=/etc/aipf/ca-bundle.pem CODEX_CA_CERTIFICATE=/etc/aipf/ca-bundle.pem NODE_EXTRA_CA_CERTS=/etc/aipf/ca-bundle.pem DO_NOT_TRACK=1 HERDR_TELEMETRY=0 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 DISABLE_TELEMETRY=1 DISABLE_ERROR_REPORTING=1 DISABLE_UPDATES=1 NO_PROXY= no_proxy= REQUESTS_CA_BUNDLE=/etc/aipf/ca-bundle.pem CURL_CA_BUNDLE=/etc/aipf/ca-bundle.pem
Subsystem sftp internal-sftp
SSHD
cat >/usr/local/bin/aipf-stop <<'STOP'
#!/bin/sh
IFS= read -r command || exit 1
[ "$command" = AIPF-STOP ] || exit 1
sync
poweroff -f
STOP
chmod 700 /usr/local/bin/aipf-stop
# An unprivileged agent does not receive an external address; these are
# fixed loopback/vsock relays, never a guest-controlled host dialer.
socat TCP-LISTEN:39145,bind=127.0.0.1,reuseaddr,fork VSOCK-CONNECT:2:4052 &
mkdir -p /var/empty; chown 0:0 /var/empty; chmod 755 /var/empty
/usr/sbin/sshd -t -f /etc/ssh/sshd_config
/usr/sbin/sshd -e -D -f /etc/ssh/sshd_config &
socat VSOCK-LISTEN:4054,reuseaddr,fork TCP:127.0.0.1:2222 &
socat VSOCK-LISTEN:4055,reuseaddr,fork EXEC:/usr/local/bin/aipf-stop &
# The core's parent is this long-lived guest service, not a transient SSH
# login. This is intentionally confined to the guest.
su -s /bin/bash agent -c 'export HOME=/data/home; . /etc/profile.d/aipf.sh; hc server start; while true; do sleep 3600; done' &
echo "GUEST: persistent agent SSH ready, NIC absent"
while true; do sleep 3600; done
