#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
[[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] || { echo "macOS VM backend requires Apple Silicon." >&2; exit 1; }
for command in python3.12 uvx curl xcrun; do command -v "$command" >/dev/null || { echo "Missing prerequisite: $command (see macos_vm/README.md)" >&2; exit 1; }; done
root=""
while (($#)); do
 case "$1" in
 --workspace-root) [[ $# -ge 2 ]] || exit 2; root="$2"; shift 2;;
 --check|--no-check) shift;;
 *) echo 'Usage: ./install.sh [--workspace-root PATH] [--check]' >&2; exit 2;;
 esac
done
[[ ! -e build/persistent/endpoint.json ]] || { echo "Stop this VM before setup/update." >&2; exit 1; }
chmod u+x ./*.sh ./*.command bin/*
if [[ -z "$root" && ! -e build/persistent/project-root.json ]]; then
  [[ -t 0 ]] || { echo "First install: supply --workspace-root PATH (parent of project folders)." >&2; exit 1; }
  read -r -p "Project root directory (all eligible immediate project directories will be shared read/write): " root
  [[ -n "$root" ]] || exit 1
fi
if [[ -n "$root" ]]; then
  /usr/bin/python3 -I -B - "$root" <<'PY'
import sys,pathlib
sys.path.insert(0,str(pathlib.Path.cwd()))
from share_config import save_root
print("Project root:",save_root(sys.argv[1]))
PY
fi
# Download official pinned artifacts only on the Mac; never from a guest.
./fetch-persistent.sh
uvx --python "$(command -v python3.12)" --from mitmproxy==12.3.2 mitmdump --version >/dev/null
./build-persistent.sh
if [[ ! -e build/persistent/data.img ]]; then
  ./start-vm.command --initialize --smoke
else
  ./start-vm.command --smoke
fi
python3 ../scripts/install_links.py
echo "Mac VM ready. First account sign-ins: macos_vm/login-{claude,codex,agy}.command"
echo "Use claude-filtered, codex-filtered, agy-filtered or source enable-filter-path.sh --cross-provider."
