#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Invoked by the APK inside a stopped, backed-up Omarchy PRoot.
set -euo pipefail
export LC_ALL=C DEBIAN_FRONTEND=noninteractive
policy=/usr/sbin/policy-rc.d
guard=/tmp/omarchy-policy-rc.d
state=/var/lib/omarchy-android

stage() { printf 'OMARCHY_APT_STAGE=%s\n' "$1"; }
absent() { [[ ! -e $1 && ! -L $1 ]]; }
audit() {
    local report
    report=$(dpkg --audit 2>&1)
    [[ -z $report ]] || exit 1
    if [[ ${1-} == --check-only ]]; then
        apt-get -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache= --simulate check
    else
        apt-get check
    fi
}
noble() {
    grep -Fxq 'ID=ubuntu' /etc/os-release
    grep -Fxq 'VERSION_ID="24.04"' /etc/os-release
    grep -Fxq 'VERSION_CODENAME=noble' /etc/os-release
    [[ $(dpkg --print-architecture) == arm64 ]] || exit 1
}

stage preflight
[[ ${OMARCHY_RUNTIME_KIND:-} == proot-app && $(id -u) == 0 ]] || exit 1
[[ -f $guard && ! -L $guard ]] || exit 1
noble
absent "$policy"
absent "$state/desktop-updater/pending.json"
for pending in "$state"/runtimes/*/pending.json; do absent "$pending"; done
audit "$@"
if [[ ${1-} == --check-only ]]; then
    stage ready
    exit 0
fi
[[ $# == 0 ]] || exit 1

# Keep both the guest's source selection and its keyrings. Failed refreshes
# must not fall back to stale package lists or a third-party-only index.
stage update
network=(-o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 -o Acquire::Retries=1)
apt-get "${network[@]}" --error-on=any update
indexes=$(apt-get indextargets --format '$(CODENAME) $(ARCHITECTURE) $(FILENAME)' \
    'Identifier: Packages' 'Origin: Ubuntu')
found=0
while read -r codename architecture file; do
    [[ $codename == noble ]] || exit 1
    if [[ $architecture == arm64 && -s $file ]]; then found=1; fi
done <<< "$indexes"
[[ $found == 1 ]] || exit 1

# Never overwrite a preexisting service policy, including a dangling symlink.
# The private template carries a unique run ID, also checked on the host.
absent "$policy"
(umask 022; set -o noclobber; cat "$guard" > "$policy")
remove_policy() {
    [[ -f $policy && ! -L $policy ]] && cmp -s "$guard" "$policy" && rm -- "$policy"
}
trap 'remove_policy || exit 1' EXIT
trap 'exit 1' HUP INT TERM
chmod 755 "$policy"
result=0
"$policy" ssh start || result=$?
[[ $result == 101 ]] || exit 1

# The Android confirmation covers this upgrade only. Keep held packages and
# locally edited conffiles, never remove packages or run autoremove.
stage upgrade
apt-get "${network[@]}" --assume-yes --no-remove --no-install-recommends \
    -o Dpkg::Options::=--force-confold -o Dpkg::Use-Pty=0 upgrade
stage verify
audit
noble
remove_policy
trap - EXIT
stage complete
