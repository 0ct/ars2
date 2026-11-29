#!/bin/sh
set -ex
ISTOREOS=${ISTOREOS:?set ISTOREOS to the iStoreOS source directory}
WIN=$(CDPATH='' cd -- "$(dirname "$0")/.." && pwd)
export PATH="/opt/homebrew/opt/make/libexec/gnubin:/opt/homebrew/opt/gnu-sed/libexec/gnubin:/opt/homebrew/opt/coreutils/libexec/gnubin:/opt/homebrew/opt/findutils/libexec/gnubin:/opt/homebrew/opt/grep/libexec/gnubin:/opt/homebrew/opt/gnu-tar/libexec/gnubin:/opt/homebrew/opt/gawk/libexec/gnubin:$PATH"
GO_PREFIX=$(brew --prefix go@1.26)
[ -x "$GO_PREFIX/bin/go" ] || { echo "Install Go first: brew install go@1.26"; exit 1; }
GOLANG_EXTERNAL_BOOTSTRAP_ROOT=$("$GO_PREFIX/bin/go" env GOROOT)
export GOLANG_EXTERNAL_BOOTSTRAP_ROOT
if [ -z "${ARS2_AUTHORIZED_KEYS:-}" ] && [ -f "$WIN/ref/ars2-authorized_keys.local" ]; then
	export ARS2_AUTHORIZED_KEYS="$WIN/ref/ars2-authorized_keys.local"
fi
SED=gsed "$WIN/scripts/apply_ars2.sh"
