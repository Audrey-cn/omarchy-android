#!/usr/bin/env bash
# Use the same launcher from a checkout on the Termux host or inside the guest.
set -euo pipefail
repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
exec "$repo/core/bin/omarchy-pocket-server" "$@"
