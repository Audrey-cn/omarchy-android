#!/usr/bin/env bash
# Build-time operations in a disposable Noble chroot only. Never run on a live guest.
set -euo pipefail
export LC_ALL=C DEBIAN_FRONTEND=noninteractive
. /etc/os-release
[[ ${OMARCHY_IMAGE_BUILD:-} == noble && $EUID == 0 && $ID == ubuntu && $VERSION_CODENAME == noble &&
   $(dpkg --print-architecture) == arm64 && -f /tmp/omarchy-packages/desktop-component.json &&
   ! / -ef /proc/1/root ]] || { echo "Expected an isolated Noble ARM64 image build" >&2; exit 1; }
doc=/usr/share/doc/omarchy-image
sources=$doc/upstream-components.tsv
upgrade=(apt-get --no-remove --no-install-recommends --with-new-pkgs
         -o Acquire::Retries=3 -o Dpkg::Options::=--force-confold)
case "${1:-}" in
    upgrade)
        # debootstrap's minbase comes from noble, before updates/security are enabled.
        # A package install alone can leave even apt and dpkg at their GA versions.
        apt-get -o APT::Update::Error-Mode=any -o Acquire::Retries=3 update
        "${upgrade[@]}" -s upgrade > /tmp/omarchy-upgrade.plan
        cat /tmp/omarchy-upgrade.plan
        if grep -Eq '^(Remv|Purg) ' /tmp/omarchy-upgrade.plan; then
            echo "Unexpected package removal during Noble refresh" >&2
            exit 1
        fi
        # Do not start services while refreshing the image.
        policy=/usr/sbin/policy-rc.d
        if [[ ! -e $policy && ! -L $policy ]]; then
            printf '#!/bin/sh\nexit 101\n' > "$policy"
            chmod 755 "$policy"
            trap 'rm -f "$policy"' EXIT
        fi
        "${upgrade[@]}" -y upgrade
        apt-get check
        ;;
    lazygit)
        url=https://github.com/jesseduffield/lazygit/releases/download/v0.69.0/lazygit_0.69.0_linux_arm64.tar.gz
        archive=/tmp/lazygit_0.69.0_linux_arm64.tar.gz
        [[ -f $archive ]] || curl --proto '=https' --proto-redir '=https' -fsSL --retry 3 "$url" -o "$archive"
        echo "ab0770a6fc15f30642f0840b7fa36c50f718b153c4c1d5f81516249b8b3f6f93  $archive" | sha256sum -c -
        mkdir -p /tmp/lazygit "$doc/lazygit"
        tar -xzf "$archive" -C /tmp/lazygit lazygit LICENSE
        install -m755 /tmp/lazygit/lazygit /usr/local/bin/lazygit
        install -m644 /tmp/lazygit/LICENSE "$doc/lazygit/"
        sed -i '/^lazygit\t/d' "$sources"
        printf 'lazygit\tv0.69.0\t%s\n' "$url" >> "$sources"
        ;;
    inventory)
        apt-get check
        dpkg --audit > /tmp/omarchy-dpkg-audit
        if [[ -s /tmp/omarchy-dpkg-audit ]]; then cat /tmp/omarchy-dpkg-audit >&2; exit 1; fi
        "${upgrade[@]}" -s upgrade > "$doc/apt-remaining.txt"
        if grep -Eq '^(Inst|Remv|Purg) ' "$doc/apt-remaining.txt"; then
            echo "Unapplied changes remain in the image" >&2
            cat "$doc/apt-remaining.txt" >&2
            exit 1
        fi
        # Build-time activation is not an upgrade by the future owner.
        # Keep the verified installed DEB for their first recovery.
        state=/var/lib/omarchy-android/desktop-updater
        [[ ! -e $state/pending.json ]]
        current=$(jq -er '.sha256' "$state/current.json")
        [[ $current =~ ^[a-f0-9]{64}$ ]]
        echo "$current  $state/$current.deb" | sha256sum -c -
        rm -f "$state/last.json"
        rm -rf "$state"/launchers-*
        find "$state" -maxdepth 1 -name '*.deb' ! -name "$current.deb" -type f -delete
        sed -i 's|https://github.com/basecamp/omarchy$|https://github.com/omacom/omarchy|' "$sources"
        dpkg-query -W -f='${db:Status-Status}\t${binary:Package}\t${Version}\n' | sed -n 's/^installed\t//p' > "$doc/packages.tsv"
        dpkg-query -W -f='${db:Status-Status}\t${binary:Package}\t${Version}\t${source:Package}\t${source:Version}\n' | sed -n 's/^installed\t//p' > "$doc/package-sources.tsv"
        printf 'index\tsha256\tdate\n' > "$doc/apt-indexes.tsv"
        for index in /var/lib/apt/lists/*_InRelease; do
            checksum=$(sha256sum "$index")
            printf '%s\t%s\t%s\n' "${index##*/}" "${checksum%% *}" "$(sed -n 's/^Date: //p' "$index")" >> "$doc/apt-indexes.tsv"
        done
        for suite in noble noble-updates noble-security; do
            grep -q "_dists_${suite}_InRelease" "$doc/apt-indexes.tsv"
        done
        sed -i '/^tailscale\t/d' "$sources"
        printf 'tailscale\t%s\thttps://pkgs.tailscale.com/stable/ubuntu\n' "$(dpkg-query -W -f='${Version}' tailscale)" >> "$sources"
        ;;
    *) echo "Usage: $0 upgrade|lazygit|inventory" >&2; exit 2 ;;
esac
