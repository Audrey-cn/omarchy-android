#!/bin/sh
# Existing Omarchy desktops invoke apt-get through PATH. Hand the specific
# system upgrade off to the APK, never run it on an unprotected live tree.
case "${1-}" in
  --no-remove)
    if [ "${2-}" = --no-install-recommends ] && [ "${3-}" = -o ] &&
       [ "${4-}" = Dpkg::Options::=--force-confold ] && [ "${5-}" = upgrade ] && [ "$#" = 5 ]; then
        printf '%s\n' 'Continue in Omarchy → System backup and rollback. No packages were changed.'
        : > "${0%/*}/request"
        exit 75
    fi
    ;;
esac
exec /usr/bin/apt-get "$@"
