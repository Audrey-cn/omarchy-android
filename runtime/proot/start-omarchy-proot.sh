#!/data/data/com.termux/files/usr/bin/bash
# Native Termux Sway, with clients in the dedicated Ubuntu guest.
set -euo pipefail
guest=omarchy-noble
container="${TERMUX__PREFIX:-$PREFIX}/var/lib/proot-distro/containers/$guest"
config="$container/rootfs/root/.config/sway/config"
if [[ ! -s "$config" || ! -f "$container/omarchy-termux-v1.json" ]] ||
   ! grep -q '"status": "ready"' "$container/omarchy-termux-v1.json"; then
    echo "Run ./install.sh --mode proot to finish installing $guest." >&2
    exit 1
fi
export TMPDIR="$PREFIX/tmp"

# Sway executes shortcuts on the host. Translate only the shipped guest commands,
# preserving personal bindings and the original container configuration.
guest_command() {
    proot-distro login "$guest" --bind "$XDG_RUNTIME_DIR:/tmp" --shared-x11 -- /usr/bin/env \
        "DISPLAY=$DISPLAY" XDG_RUNTIME_DIR=/tmp "WAYLAND_DISPLAY=$WAYLAND_DISPLAY" \
        "SWAYSOCK=/tmp/${SWAYSOCK##*/}" PULSE_SERVER=unix:/tmp/pulse \
        LANG=zh_CN.UTF-8 LC_ALL=zh_CN.UTF-8 DBUS_SESSION_BUS_ADDRESS=unix:path=/tmp/omarchy-dbus.sock \
        GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx XMODIFIERS=@im=fcitx "$@"
}
if [[ ${1:-} == --guest ]]; then
    shift
    guest_command "$@"
    exit
fi

exec 9>>"$TMPDIR/omarchy-noble.lock"
flock -n 9 || { echo "Omarchy already running or installing." >&2; exit 1; }
export DISPLAY="${OMARCHY_X11_DISPLAY:-:0}"
[[ "$DISPLAY" =~ ^:[0-9]+$ ]] || { echo "Expected an X display such as :2" >&2; exit 1; }
xsocket="$TMPDIR/.X11-unix/X${DISPLAY#:}"
if [[ -e "$xsocket" || -e "$TMPDIR/.X${DISPLAY#:}-lock" ]]; then
    echo "X display $DISPLAY is occupied. Choose another with OMARCHY_X11_DISPLAY=:2." >&2
    exit 1
fi

run=$(mktemp -d "$TMPDIR/omarchy.XXXXXX")
host_runtime=${XDG_RUNTIME_DIR:-$TMPDIR}
cleanup() {
    trap - EXIT
    if [[ -n ${sway_pid:-} ]]; then kill "$sway_pid" 2>/dev/null || true; fi
    if [[ -n ${x_pid:-} ]]; then kill "$x_pid" 2>/dev/null || true; fi
    if [[ -n ${audio:-} ]]; then XDG_RUNTIME_DIR="$host_runtime" pactl unload-module "$audio" || true; fi
    rm -rf -- "$run"
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP

export XDG_RUNTIME_DIR="$host_runtime"
pulseaudio --start --exit-idle-time=-1 9>&-
audio=$(pactl load-module module-native-protocol-unix socket="$run/pulse" auth-anonymous=1)
termux-x11 "$DISPLAY" -ac 9>&- &
x_pid=$!
for ((i=0; i<100; i++)); do
    [[ -S "$xsocket" ]] && break
    kill -0 "$x_pid"
    sleep 0.1
done
[[ -S "$xsocket" ]] || { echo "Termux:X11 startup timed out." >&2; exit 1; }
am start -n com.termux.x11/.MainActivity >/dev/null

export XDG_RUNTIME_DIR="$run"
# The theme renderer writes several configs and calls swaymsg. Only initialize
# it in a live session and only while all those files are still factory defaults.
python3 - "$container" "$run" <<'CHECK'
from pathlib import Path
import hashlib, json, sys
container, run = map(Path, sys.argv[1:])
home = container / "rootfs/root"
config = home / ".config/sway/config"
seeds = json.loads((container / "omarchy-termux-v1.json").read_text())["files"]
custom = [home / ".config" / item for item in ("waybar", "wofi", "mako", "fuzzel", "omarchy/current")]
custom.append(home / ".local/state/omarchy/current")
if (not config.is_symlink() and seeds.get("root/.config/sway/config") == hashlib.sha256(config.read_bytes()).hexdigest()
        and not any(path.exists() or path.is_symlink() for path in custom)):
    (run / "first-theme").touch()
CHECK
sed -E 's@^(bindsym .* exec )(alacritty|/usr/local/bin/omarchy-(menu-ui|dock))( |$)@\1bash ~/start-omarchy-noble.sh --guest \2\4@' \
    "$config" > "$run/sway.conf"
unset SWAYSOCK WAYLAND_DISPLAY
WLR_BACKENDS=x11 WLR_RENDERER=pixman WLR_NO_HARDWARE_CURSORS=1 sway -c "$run/sway.conf" 9>&- &
sway_pid=$!
for ((i=0; i<100; i++)); do
    kill -0 "$sway_pid"
    for socket in "$run"/wayland-*; do
        if [[ -S "$socket" ]]; then export WAYLAND_DISPLAY="${socket##*/}"; fi
    done
    for socket in "$run"/sway-ipc.*.sock; do
        if [[ -S "$socket" ]]; then export SWAYSOCK="$socket"; fi
    done
    if [[ -n ${WAYLAND_DISPLAY:-} && -n ${SWAYSOCK:-} ]] && swaymsg -t get_outputs >/dev/null; then
        break
    fi
    sleep 0.1
done
[[ -n ${WAYLAND_DISPLAY:-} && -n ${SWAYSOCK:-} ]] || { echo "Sway startup timed out." >&2; exit 1; }
swaymsg -t get_outputs >/dev/null

# Keep this login alive. PRoot normally terminates descendants when it exits.
guest_command /bin/bash -ec '
    swaymsg -t get_outputs >/dev/null
    [[ -s /etc/machine-id ]] || dbus-uuidgen > /etc/machine-id
    dbus-daemon --session --address="$DBUS_SESSION_BUS_ADDRESS" --fork --nopidfile
    fcitx5 -d
    mako &
    if [[ -f /tmp/first-theme ]]; then
        /usr/local/bin/omarchy-theme-engine.py restore
    else
        /usr/local/bin/omarchy-theme-engine.py ensure-bg
        if [[ -s /root/.config/waybar/config.jsonc && -s /root/.config/waybar/style.css ]]; then
            /usr/local/bin/launch-waybar
        else
            waybar &
        fi
    fi
    alacritty &
    echo "Omarchy is connected to Sway. Close Sway or press Ctrl+C to stop."
    exec swaymsg -m -t subscribe "[\"shutdown\"]"
'
