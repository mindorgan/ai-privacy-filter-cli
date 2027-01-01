#!/bin/sh
# Install only user-owned CLI entry points. Source stays in this directory.
set -eu
umask 077
DIR=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
case "$(uname -s)" in
  Darwin) test -x /usr/bin/sandbox-exec || { echo 'macOS sandbox-exec required.' >&2; exit 1; };;
  Linux) command -v bwrap >/dev/null || { echo 'Install bubblewrap for this Linux distribution first.' >&2; exit 1; };;
  *) echo 'Windows: run windows/install.ps1 with WSL2. Native Windows is not supported.' >&2; exit 1;;
esac
for name in python3 uvx curl; do
  command -v "$name" >/dev/null || { echo "Missing required tool: $name (see README.md)" >&2; exit 1; }
done
python3 -c 'import sys; assert sys.version_info >= (3,9), "Python 3.9+ required"'
BIN="$HOME/.local/bin"
mkdir -p "$BIN"
link() {
  src="$DIR/$2"; dst="$BIN/$1"
  test -f "$src" || { echo "Missing source: $src" >&2; exit 1; }
  if [ -L "$dst" ]; then
    [ "$(readlink "$dst")" = "$src" ] || { echo "Existing different link, not replacing: $dst" >&2; exit 1; }
  elif [ -e "$dst" ]; then
    echo "Existing file, not replacing: $dst" >&2; exit 1
  else
    ln -s "$src" "$dst"
  fi
}
# Set executable mode as ZIP readers may discard Unix permissions.
chmod u+x "$DIR"/filter_cli.py "$DIR"/*-filtered.py "$DIR"/filter-log.py "$DIR"/*-filter-log.py "$DIR"/stop-filter.py "$DIR"/stop-*-filter.py "$DIR"/*.sh
link ai-privacy-filter filter_cli.py
link claude-filtered claude-filtered.py
link codex-filtered codex-filtered.py
link antigravity-filtered antigravity-filtered.py
link claude-filter-log filter-log.py
link codex-filter-log codex-filter-log.py
link antigravity-filter-log antigravity-filter-log.py
link claude-filter-stop stop-filter.py
link codex-filter-stop stop-codex-filter.py
link antigravity-filter-stop stop-antigravity-filter.py
echo "Installed CLI filter commands in $BIN. Keep source directory at $DIR."
echo 'If needed, add $HOME/.local/bin to PATH. The ordinary agent commands remain unchanged.'
case "${1:-}" in
  --check) for p in claude codex antigravity; do python3 "$DIR/filter_cli.py" check "$p"; done;;
  ''|--no-check) echo 'Run ai-privacy-filter check claude (or codex/antigravity) before using. Every launch also runs a mandatory check.';;
  *) echo 'Usage: ./install.sh [--check]' >&2; exit 2;;
esac
