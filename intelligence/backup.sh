#!/bin/sh
set -eu
umask 077
dir=$(mktemp -d "${1:?private backup directory}/di.XXXXXXXX")
pg_dump -Fc --schema=di -f "$dir/di.dump"
pg_restore -l "$dir/di.dump" >/dev/null
echo "$dir/di.dump"
