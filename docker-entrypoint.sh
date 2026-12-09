#!/bin/sh
set -eu

if [ "$(id -u)" -eq 0 ]; then
    data_dir="${IRIS_DATA_DIR:-/data}"
    mkdir -p "$data_dir"
    chown 10001:10001 "$data_dir"
    exec setpriv --reuid=10001 --regid=10001 --clear-groups -- "$@"
fi

exec "$@"
