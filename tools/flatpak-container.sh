#!/bin/sh
# Run a command in the Flatpak builder container.
# The image already has org.gnome.Platform//51 and org.gnome.Sdk//51.
# All paths are relative to the worktree, so many worktrees can run at once.
# Usage: flatpak-container.sh [-v host:container[:opts]]... -- sh -euc '<script>' [args]
set -eu

: "${CONTAINER_ENGINE:=podman}"
: "${FLATPAK_IMAGE:?FLATPAK_IMAGE is not set}"

if ! command -v "$CONTAINER_ENGINE" >/dev/null 2>&1; then
  echo "Container engine '$CONTAINER_ENGINE' not found. Install it or set CONTAINER_ENGINE." >&2
  exit 1
fi

mkdir -p .flatpak-cache
volumes=""
while [ "$#" -gt 0 ] && [ "$1" != "--" ]; do
  case "$1" in
    -v) volumes="$volumes -v $2"; shift 2 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
[ "${1:-}" = "--" ] && shift

# bubblewrap inside flatpak-builder needs --privileged.
# shellcheck disable=SC2086
exec "$CONTAINER_ENGINE" run --rm --privileged \
  -v "$PWD":/src:Z -v "$PWD/.flatpak-cache":/root/.cache:Z $volumes \
  -w /src "$FLATPAK_IMAGE" "$@"
