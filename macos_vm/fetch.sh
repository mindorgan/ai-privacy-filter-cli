#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p assets
base=https://dl-cdn.alpinelinux.org/alpine/v3.25
fetch() { [[ -f "assets/$1" ]] || curl -fLsS --retry 2 --max-time 120 -o "assets/$1" "$2"; }
fetch alpine-minirootfs-3.25.0-aarch64.tar.gz "$base/releases/aarch64/alpine-minirootfs-3.25.0-aarch64.tar.gz"
fetch vmlinuz-virt "$base/releases/aarch64/netboot-3.25.0/vmlinuz-virt"
fetch config-virt "$base/releases/aarch64/netboot-3.25.0/config-7.3.7-1-virt"
fetch initramfs-virt "$base/releases/aarch64/netboot-3.25.0/initramfs-virt"
fetch modloop-virt "$base/releases/aarch64/netboot-3.25.0/modloop-virt"
for pkg in libncursesw-6.6_p20261114-r0 ncurses-terminfo-base-6.6_p20261114-r0 openssl-3.5.10-r0 readline-8.3.3-r1 socat-1.8.1.3-r1; do
  fetch "$pkg.apk" "$base/main/aarch64/$pkg.apk"
done
(cd assets; shasum -a 256 -c ../ASSETS.sha256)
