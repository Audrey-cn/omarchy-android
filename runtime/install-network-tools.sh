#!/usr/bin/env bash
# Ubuntu provisioning. Use --required when building offline installation media.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt_options=(-o Acquire::Retries=0 -o Acquire::http::Timeout=5 -o Acquire::https::Timeout=5)
required=0
if [[ ${1:-} == --required ]]; then
    required=1
    apt_options=(-o Acquire::Retries=3 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30)
fi

if command -v ssh >/dev/null && command -v wayvnc >/dev/null && [[ -x /usr/sbin/sshd ]] &&
    command -v tailscale >/dev/null && command -v tailscaled >/dev/null; then
    exit 0
fi

if [[ ${1:-} == --refresh ]]; then
    apt-get "${apt_options[@]}" -qq update || true
fi

policy=/usr/sbin/policy-rc.d
if [[ ! -e $policy && ! -L $policy ]]; then
    # Package postinst hooks must leave server startup to the opt-in launcher.
    (umask 022; set -o noclobber; printf '#!/bin/sh\nexit 101\n' > "$policy")
    trap 'rm -f -- "$policy"' EXIT
    chmod 755 "$policy"
fi

blocks_start() {
    local action status
    for action in start restart; do
        status=0
        "$policy" "$1" "$action" >/dev/null 2>&1 || status=$?
        [[ $status == 101 ]] || return 1
    done
}

package_failure() {
    printf 'Could not provision Ubuntu %s.\n' "$1" >&2
    (( ! required ))
}

install_packages() {
    apt-get "${apt_options[@]}" install -y --no-install-recommends "$@"
}

if ! command -v ssh >/dev/null; then
    install_packages openssh-client || package_failure 'OpenSSH client'
fi
if ! command -v wayvnc >/dev/null; then
    install_packages wayvnc || package_failure WayVNC
fi
if [[ ! -x /usr/sbin/sshd ]]; then
    if ! blocks_start ssh || ! install_packages openssh-server; then
        package_failure 'OpenSSH server'
    fi
fi

enable_tailscale_source() {
    local key=/usr/share/keyrings/tailscale-archive-keyring.gpg
    local source=/etc/apt/sources.list.d/tailscale.list
    local download
    if [[ ! -e $source && ! -e /etc/apt/sources.list.d/tailscale.sources ]]; then
        # Scope the vendor key to its Ubuntu 24.04 repository.
        if [[ ! -s $key ]]; then
            download=$(mktemp) || return
            if ! curl -fsSL --proto '=https' --proto-redir '=https' --connect-timeout 5 --max-time 30 \
                https://pkgs.tailscale.com/stable/ubuntu/noble.noarmor.gpg -o "$download" ||
                ! install -m 644 "$download" "$key"; then
                rm -f -- "$download"
                return 1
            fi
            rm -f -- "$download"
        fi
        printf 'deb [signed-by=%s] https://pkgs.tailscale.com/stable/ubuntu noble main\n' "$key" > "$source" || return
    fi
    apt-get "${apt_options[@]}" -qq update
}

if ! command -v tailscale >/dev/null || ! command -v tailscaled >/dev/null; then
    if ! blocks_start tailscaled ||
        ! { apt-cache show tailscale >/dev/null 2>&1 || enable_tailscale_source; } ||
        ! install_packages tailscale; then
        package_failure Tailscale
    fi
fi
