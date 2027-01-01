#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
# Existing persistent lab image required. No new SSH port on external interfaces.
exec /usr/bin/python3 -I -B persistent_lab.py "$@"
