#!/bin/sh
cd "$(dirname "$0")" || exit 1
exec "$PWD/stop-filter.sh"
