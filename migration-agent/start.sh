#!/bin/sh
set -eu
exec python3 -X utf8 "$(dirname "$0")/dispatch.py" "$@"
