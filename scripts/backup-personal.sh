#!/usr/bin/env bash
# Local, unencrypted migration archive. Never commit or share personal backups.
set -euo pipefail
umask 077
command -v python3 >/dev/null || { echo "python3 is required for archive verification" >&2; exit 1; }
adb=(adb)
if [[ -n ${1:-} ]]; then adb+=(-s "$1"); fi

# Keep the output on the same filesystem for atomic, no-clobber publication.
out="./omarchy-personal-backup-$(date +%Y%m%d-%H%M%S).tar.gz"
pid=
tmp=
cleanup() {
    if [[ -n $pid ]]; then
        kill "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    fi
    if [[ -n $tmp ]]; then rm -f -- "$tmp"; fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP
tmp=$(mktemp "./.omarchy-personal-backup.XXXXXXXX")
chmod 600 "$tmp"

# Only fixed paths enter this command. A guest need not have every app installed.
# exec-out does not reliably propagate remote exit status: require a final receipt
# listing the selected regular files, emitted only after tar itself succeeds.
remote=$(cat <<'REMOTE'
if [ -d /data/omarchy-chroot/rootfs/root ]; then
    cd /data/omarchy-chroot/rootfs/root || exit 1
else
    cd /data/ubuntu/root || exit 1
fi
set --
for file in .cc-switch/cc-switch.db .cc-switch/settings.json .claude/settings.json \
    .codex/config.toml .codex/auth.json .codex/mimo-models.json .codex/.codex-global-state.json \
    .hermes/config.yaml .hermes/.env .hermes/auth.json .hermes/ui-preferences.json; do
    [ ! -L "$file" ] || exit 1
    if [ -e "$file" ]; then
        [ -f "$file" ] && [ -r "$file" ] || exit 1
        set -- "$@" "$file"
    fi
done
[ "$#" -gt 0 ] || exit 1
tar -czf - "$@" && printf "\nOMARCHY_BACKUP_OK %s\n" "$*"
REMOTE
)
"${adb[@]}" exec-out "if [ \$(id -u) = 0 ]; then sh -c '$remote'; else su -c '$remote'; fi" > "$tmp" &
pid=$!
if ! wait "$pid"; then
    pid=
    echo "ADB backup transfer failed." >&2
    exit 1
fi
pid=

python3 - "$tmp" "$out" <<'PY'
import gzip
import os
import sys
import tarfile
import zlib

path, dest = sys.argv[1:]
marker = b"\nOMARCHY_BACKUP_OK "
with open(path, "r+b") as stream:
    size = stream.seek(0, os.SEEK_END)
    stream.seek(max(0, size - 1024))
    tail = stream.read()
    _, found, receipt = tail.rpartition(marker)
    if not found or not receipt.endswith(b"\n"):
        sys.exit("Remote backup failed or was interrupted; check root access, guest and configs.")
    expected = receipt.decode("ascii").split()
    stream.truncate(size - len(marker) - len(receipt))

try:
    with gzip.open(path, "rb") as data:
        with tarfile.open(fileobj=data, mode="r|") as archive:
            names = []
            for entry in archive:
                if not entry.isfile():
                    sys.exit("Expected regular files in backup.")
                names.append(entry.name)
        # tar stops at its own end marker; consume gzip to verify the CRC/trailer.
        while data.read(65536):
            pass
    if not expected or names != expected:
        sys.exit("Incomplete backup: archive does not match remote file list.")
    os.link(path, dest)
except (OSError, EOFError, tarfile.TarError, zlib.error) as error:
    sys.exit(f"Cannot verify or publish personal backup: {error}")
PY
echo "Saved unencrypted personal archive: $out (mode 600 — keep private!)"
