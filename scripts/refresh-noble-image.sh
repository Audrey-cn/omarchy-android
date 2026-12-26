#!/usr/bin/env bash
# Refresh the last public *clean* image on a disposable Ubuntu ARM64 builder.
# The only accepted input is the digest-pinned release, never a user's guest.
set -euo pipefail
if [[ $# != 3 || $EUID != 0 || $(uname -sm) != "Linux aarch64" ]]; then
    echo "Usage on Linux ARM64: sudo $0 BASE.tar.zst VERIFIED_DESKTOP_DIR NEW_OUTPUT" >&2
    exit 2
fi
base=$(realpath "$1")
desktop=$(realpath "$2")
out=$(realpath -m "$3")
[[ -f $base && -d $desktop && ! -e $out && ! -L $3 ]]
repo=$(cd "$(dirname "$0")/.." && pwd -P)
cd "$repo"
export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0="$repo"
sha=$(git rev-parse HEAD)
[[ -z $(git status --porcelain) ]] || { echo "Build from a clean checkout" >&2; exit 1; }
runtime_sha=6c8d51b24f4c657328692d0fad7cb21090bf23a3
base_sha=9702d76bfb57b78978be256015e8416c4ee4db63df543323c6074733cf77b29c
echo "$base_sha  $base" | sha256sum -c -
python3 scripts/verify-component-release.py "$desktop" --source-sha "$sha" \
    --version "$(python3 -c 'import json; print(json.load(open("scripts/desktop-release.json"))["version"])')" \
    --component desktop
workspace=$(mktemp -d /var/tmp/omarchy-image.XXXXXXXX)
# Keep staging private on the host but let the unprivileged APT downloader
# traverse / inside the chroot.
stage=$workspace/rootfs
# Only the private namespace below can see any bind mounts. Wait for it to
# terminate before deleting the staging tree, including on failure.
trap 'rm -rf --one-file-system -- "$workspace"' EXIT
mkdir -m755 "$stage"
tar --zstd --numeric-owner -xpf "$base" -C "$stage"
mkdir -p "$stage/tmp/omarchy-packages"
cp "$desktop"/omarchy-android-desktop_*_all.deb "$desktop/desktop-component.json" "$stage/tmp/omarchy-packages/"
install -m755 core/bin/omarchy-component-update "$stage/tmp/omarchy-component-update"
install -m644 scripts/noble-image-packages.sh "$stage/tmp/"
install -m644 LICENSE LICENSES.md apps/android/COPYING "$stage/usr/share/doc/omarchy-image/"
install -m644 apps/android/container/omarchy.tiny.yaml "$stage/.tiny.yaml"
cp -L --remove-destination /etc/resolv.conf "$stage/etc/resolv.conf"
unshare --mount --propagation private /bin/bash -e -s "$stage" <<'HOST'
root=$1
for fs in dev proc sys; do mount --bind "/$fs" "$root/$fs"; done
mount -t devpts -o newinstance,ptmxmode=0666,mode=0620,gid=5 devpts "$root/dev/pts"
chroot "$root" /usr/bin/env -i HOME=/root PATH=/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    OMARCHY_IMAGE_BUILD=noble OMARCHY_RUNTIME_KIND=proot-app OMARCHY_RUNTIME_API=1 OMARCHY_APK_VERSION_CODE=64 \
    /bin/bash -e <<'GUEST'
set -o pipefail
# The published base already has ca-certificates and the two vendor keyrings.
sed -i 's|http://ports.ubuntu.com/|https://ports.ubuntu.com/|g' /etc/apt/sources.list
bash /tmp/noble-image-packages.sh upgrade
bash /tmp/noble-image-packages.sh lazygit
dir=/tmp/omarchy-packages
python3 /tmp/omarchy-component-update install desktop --candidate-dir "$dir" \
    --catalog-sha256 "$(sha256sum "$dir/desktop-component.json" | cut -d' ' -f1)" --runtime-kind proot
# APK64+ checks two regular launchers before PRoot starts.
for cmd in omarchy-chromium omarchy-playwright128; do
    cp -L --remove-destination "/usr/lib/omarchy-android/desktop/bin/$cmd" "/usr/local/bin/$cmd"
    chmod 755 "/usr/local/bin/$cmd"
done
/usr/local/bin/omarchy-playwright128 check
/usr/local/bin/omarchy-audio-bridge.py --check
/usr/local/bin/sway --version
/usr/local/bin/lazygit --version
HOME=/tmp /opt/omarchy-chromium128/browsers/chromium-1129/chrome-linux/chrome --version
bash /tmp/noble-image-packages.sh inventory
apt-get clean
rm -rf /var/lib/apt/lists/* /tmp/*
rm -f /etc/ssh/ssh_host_*_key /etc/ssh/ssh_host_*_key.pub /var/lib/systemd/random-seed
rm -f /var/lib/dbus/machine-id /etc/machine-id /etc/resolv.conf
install -m644 /dev/null /etc/machine-id
ln -s /etc/machine-id /var/lib/dbus/machine-id
printf 'nameserver 223.5.5.5\nnameserver 119.29.29.29\nnameserver 8.8.8.8\nnameserver 1.1.1.1\n' > /etc/resolv.conf
GUEST
HOST
python3 scripts/prepare-initial-image.py --rootfs "$stage" --source-sha "$sha" \
    --component-source-sha "$sha" --runtime-source-sha "$runtime_sha" --base-sha256 "$base_sha" \
    --desktop-catalog "$desktop/desktop-component.json" --output-dir "$out"
(cd "$out"; sha256sum -c SHA256SUMS)
