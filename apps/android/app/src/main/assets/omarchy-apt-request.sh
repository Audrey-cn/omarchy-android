#!/bin/sh
# Compatibility for Omarchy desktop versions installed before the maintenance UI.
# Match only their two upgrade commands. The APK has a separate, clean PATH.
request_upgrade() {
    printf '%s\n' '请在 Omarchy 应用「系统备份与回滚」中确认升级。尚未执行系统升级。'
    # The application watches CLOSE_WRITE. A fresh file avoids following links.
    (umask 077; set -C; : > "${0%/*}/request-$$") || exit 1
    exit 75
}
if [ "$#" = 1 ] && [ "$1" = upgrade ]; then
    request_upgrade
elif [ "$#" = 5 ] && [ "$1" = --no-remove ] && [ "$2" = --no-install-recommends ] &&
     [ "$3" = -o ] && [ "$4" = Dpkg::Options::=--force-confold ] && [ "$5" = upgrade ]; then
    request_upgrade
fi
exec /usr/bin/apt-get "$@"
