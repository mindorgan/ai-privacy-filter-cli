#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
test ! -e build/persistent/endpoint.json || { echo "Stop the VM before building"; exit 1; }
test "$(uname -m)" = arm64
mkdir -p build
(cd assets; shasum -a 256 -c ../ASSETS.sha256)
(cd assets; /usr/bin/python3 -I -B - <<'PYKERNEL'
from pathlib import Path
import struct,gzip
data=Path("vmlinuz-virt").read_bytes()
assert data[4:8]==b"zimg"
off,size=struct.unpack_from("<II",data,8)
raw=gzip.decompress(data[off:off+size])
assert raw[56:60]==b"ARM\x64"
Path("Image").write_bytes(raw)
PYKERNEL
)
(cd persist-assets; shasum -a 256 -c ../PERSIST-ASSETS.sha256)
r="$(mktemp -d /tmp/aipf-vm-persist-root.XXXXXX)"; trap 'rm -rf "$r"' EXIT
/usr/bin/bsdtar -xpf assets/alpine-minirootfs-3.25.0-aarch64.tar.gz -C "$r"
chmod 755 "$r"
mkdir -p "$r/pkgs" "$r/etc/profile.d"
/usr/bin/bsdtar -xpf assets/initramfs-virt -C "$r" 'usr/lib/modules'
while IFS= read -r f; do
  if [[ -f "persist-assets/$f" ]]; then cp "persist-assets/$f" "$r/pkgs/"; else cp "assets/$f" "$r/pkgs/"; fi
done < PERSIST-PACKAGES.txt
cp persistent-init.sh "$r/init"
(cd "$r"; find . -print0 | /usr/bin/cpio -0 -o -H newc -R 0:0 2>/dev/null | gzip -1) > build/persistent.cpio.gz
/usr/bin/xcrun swiftc -module-cache-path build/module-cache PersistentRunner.swift -o build/persistent-runner
/usr/bin/codesign --force --sign - --entitlements Virtualization.entitlements build/persistent-runner
mkdir -p build/persistent/control build/persistent/mac-herdr
chmod 700 build/persistent build/persistent/control
for f in codex-package.tar.gz claude-musl.tgz herdr-linux.tar.gz ubuntu-base-26.04.1-base-arm64.tar.gz agy-linux-arm64.tar.gz claude-glibc.tgz; do
  if [[ -e "build/persistent/control/$f" ]]; then cmp -s "persist-assets/$f" "build/persistent/control/$f" || { echo "Existing staging package differs: $f"; exit 1; }
  else cp -c "persist-assets/$f" "build/persistent/control/$f" || cp "persist-assets/$f" "build/persistent/control/$f"; fi
done
if [[ ! -e build/persistent/id_ed25519 ]]; then /usr/bin/ssh-keygen -q -t ed25519 -N '' -C aipf-vm-lab -f build/persistent/id_ed25519; fi
/usr/bin/ssh-keygen -y -f build/persistent/id_ed25519 > build/persistent/control/id_ed25519.pub
/usr/bin/bsdtar -xpf persist-assets/herdr-mac.tar.gz -C build/persistent/mac-herdr herdr-core
ln -sf herdr-core build/persistent/mac-herdr/hc
