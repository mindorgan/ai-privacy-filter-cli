#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
./fetch.sh
mkdir -p persist-assets
fetch() { [[ -f "persist-assets/$1" ]] || curl -fLsS --retry 2 --max-time 180 -o "persist-assets/$1" "$2"; }
fetch codex-package.tar.gz https://github.com/openai/codex/releases/download/rust-v0.180.0/codex-package-aarch64-unknown-linux-musl.tar.gz
fetch claude-musl.tgz https://registry.npmjs.org/@anthropic-ai/claude-code-linux-arm64-musl/-/claude-code-linux-arm64-musl-2.1.358.tgz
fetch herdr-linux.tar.gz https://releases.herdr.dev/core/0.1.23/herdr-core-linux-aarch64.tar.gz
fetch herdr-mac.tar.gz https://releases.herdr.dev/core/0.1.23/herdr-core-macos-aarch64.tar.gz
fetch ubuntu-base-26.04.1-base-arm64.tar.gz https://cdimage.ubuntu.com/ubuntu-base/releases/26.04/release/ubuntu-base-26.04.1-base-arm64.tar.gz
fetch agy-linux-arm64.tar.gz https://storage.googleapis.com/antigravity-public/antigravity-cli/1.6.7-6098544143237120/linux-arm/cli_linux_arm64.tar.gz
fetch claude-glibc.tgz https://registry.npmjs.org/@anthropic-ai/claude-code-linux-arm64/-/claude-code-linux-arm64-2.1.358.tgz
while IFS= read -r f; do
  if [[ ! -f "assets/$f" ]]; then fetch "$f" "https://dl-cdn.alpinelinux.org/alpine/v3.25/main/aarch64/$f"; fi
done < PERSIST-PACKAGES.txt
(cd persist-assets; shasum -a 256 -c ../PERSIST-ASSETS.sha256)
