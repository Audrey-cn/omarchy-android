#!/usr/bin/env bash
# Best-effort Ubuntu provisioning. Run in the guest after the desktop setup.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
apt_options=(-o Acquire::Retries=0 -o Acquire::http::Timeout=5 -o Acquire::https::Timeout=5)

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

packages=(openssh-client)
if blocks_start ssh; then packages+=(openssh-server); fi
apt-get "${apt_options[@]}" install -y --no-install-recommends "${packages[@]}" ||
    printf 'Optional Ubuntu OpenSSH packages could not be installed.\n' >&2

if ! command -v tailscale >/dev/null && blocks_start tailscaled &&
    apt-cache show tailscale >/dev/null 2>&1; then
    apt-get "${apt_options[@]}" install -y --no-install-recommends tailscale ||
        printf 'Optional Ubuntu Tailscale CLI could not be installed.\n' >&2
fi
