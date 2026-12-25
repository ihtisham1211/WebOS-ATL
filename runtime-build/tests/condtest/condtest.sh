#!/bin/sh
# condtest.sh BIONIC_TREE: BIONIC_TREE is patch-tree.sh's checkout of bionic. Run it on armel for the TV's timespec.
set -e
D=$(mktemp -d); trap 'rm -rf "$D"' EXIT
gcc -D_GNU_SOURCE -DLIBPTHREAD="\"$1/pthread_wrapper/libpthread.c\"" -o "$D/t" "$(dirname "$0")/condtest.c" -lpthread
"$D/t"
