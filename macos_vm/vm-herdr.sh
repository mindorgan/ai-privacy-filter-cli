#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
exec ./vm-ssh.sh hc "$@"
