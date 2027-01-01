#!/bin/bash
# Local-only authenticated access to the active prototype VM.
set -euo pipefail
cd "$(dirname "$0")"
exec /usr/bin/python3 -I -B vm_ssh.py "$@"
