#!/usr/bin/env bash
# Run on the Android Termux host, or in an Ubuntu guest for Tailscale SSH.
set -euo pipefail

usage() {
    cat <<'USAGE'
Usage: ./scripts/home-server-mode.sh [--ssh-port 8022] [--with-vnc] [--vnc-port 5901]
                                    [--with-tailscale] [--no-screen] [--once | --check | --dry-run]

--with-tailscale            Use Tailscale SSH on port 22 in userspace mode.
--no-screen                 Keep serving without redrawing the terminal.
--once, --check, --dry-run  Print one read-only status snapshot and exit.
TAILSCALE_IP                Optional Tailscale IPv4 override from the Android app.
USAGE
}

die() { printf '%s\n' "$*" >&2; exit 1; }
argument_error() { printf '%s\n' "$*" >&2; exit 2; }

ssh_port=8022
custom_ssh_port=0
vnc_port=5901
with_vnc=0
with_tailscale=0
screen=1
snapshot=0
while (( $# )); do
    case "$1" in
        --ssh-port|--vnc-port)
            [[ ${2:-} =~ ^[0-9]{1,5}$ ]] && (( 10#$2 >= 1 && 10#$2 <= 65535 )) ||
                argument_error "$1 requires a port from 1 to 65535."
            if [[ $1 == --ssh-port ]]; then
                ssh_port=$((10#$2))
                custom_ssh_port=1
            else
                vnc_port=$((10#$2))
            fi
            shift
            ;;
        --with-vnc) with_vnc=1 ;;
        --with-tailscale) with_tailscale=1 ;;
        --no-screen) screen=0 ;;
        --once|--check|--dry-run) snapshot=1 ;;
        -h|--help) usage; exit 0 ;;
        *) argument_error "Unknown argument: $1" ;;
    esac
    shift
done
if (( with_tailscale )); then
    if (( custom_ssh_port && ssh_port != 22 )); then
        argument_error 'Tailscale SSH uses port 22.'
    fi
    ssh_port=22
fi
if (( with_vnc && ssh_port == vnc_port )); then
    argument_error 'SSH and VNC must use different ports.'
fi
if (( snapshot )) || [[ ! -t 1 || ${TERM:-dumb} == dumb ]]; then screen=0; fi

tailscale_state_dir=/var/lib/tailscale
tailscale_run_dir=/run/tailscale
if [[ ${PREFIX:-} == */com.termux*/files/usr && ! -r /etc/os-release ]]; then
    tailscale_state_dir=$PREFIX/var/lib/tailscale
    tailscale_run_dir=$PREFIX/var/run/tailscale
fi
tailscale_socket=$tailscale_run_dir/tailscaled.sock
tailscale_cli=(tailscale)
if (( with_tailscale )); then tailscale_cli+=("--socket=$tailscale_socket"); fi
if command -v timeout >/dev/null; then tailscale_cli=(timeout 2 "${tailscale_cli[@]}"); fi

is_ipv4() {
    local pattern='^(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})\.(0|[1-9][0-9]{0,2})$'
    [[ $1 =~ $pattern ]] &&
        (( BASH_REMATCH[1] <= 255 && BASH_REMATCH[2] <= 255 &&
           BASH_REMATCH[3] <= 255 && BASH_REMATCH[4] <= 255 ))
}

is_tailscale_ip() {
    is_ipv4 "$1" &&
        (( BASH_REMATCH[1] == 100 && BASH_REMATCH[2] >= 64 && BASH_REMATCH[2] <= 127 ))
}

if (( ! with_tailscale )) && [[ -n ${TAILSCALE_IP:-} ]] && ! is_tailscale_ip "$TAILSCALE_IP"; then
    argument_error 'TAILSCALE_IP must be an IPv4 address in 100.64.0.0/10.'
fi

extract_inet() {
    awk '{for (i = 1; i < NF; i++) if ($i == "inet") {
        sub(/^addr:/, "", $(i+1)); sub(/\/.*/, "", $(i+1)); print $(i+1)
    }}'
}

tailscale_ipv4() {
    local address=
    if (( ! with_tailscale )) && [[ -n ${TAILSCALE_IP:-} ]]; then printf '%s\n' "$TAILSCALE_IP"; return; fi
    if command -v tailscale >/dev/null; then
        address=$("${tailscale_cli[@]}" ip -4 2>/dev/null) || address=
        if is_tailscale_ip "$address"; then printf '%s\n' "$address"; return; fi
    fi
    if (( with_tailscale )); then return 0; fi
    local interface
    for interface in tun0 tailscale0; do
        while IFS= read -r address; do
            if is_tailscale_ip "$address"; then printf '%s\n' "$address"; return; fi
        done < <({ ip -o -4 addr show dev "$interface"; ifconfig "$interface"; } 2>/dev/null | extract_inet)
    done
    return 0
}

lan_ipv4() {
    local address interface
    # Prefer Wi-Fi/Ethernet even when an Android VPN owns the default route.
    while IFS= read -r address; do
        if is_ipv4 "$address"; then printf '%s\n' "$address"; return; fi
    done < <(ip -o -4 addr show scope global 2>/dev/null |
        awk '$2 ~ /^(wlan|eth|en|wlp|usb)/' | extract_inet)
    for interface in wlan0 eth0 en0; do
        address=$(ifconfig "$interface" 2>/dev/null | extract_inet | awk 'NR == 1')
        if is_ipv4 "$address"; then printf '%s\n' "$address"; return; fi
    done
    address=$(getprop dhcp.wlan0.ipaddress 2>/dev/null) || address=
    if is_ipv4 "$address"; then printf '%s\n' "$address"; fi
}

host_name=$(hostname 2>/dev/null || uname -n)
ssh_user=$(id -un)
row=1
render_status() {
    local lan tail used up
    lan=$(lan_ipv4)
    tail=$(tailscale_ipv4)
    used=$(awk '
        /^MemTotal:/ { total=$2 }
        /^MemAvailable:/ { available=$2; found=1 }
        END { if (total && found) printf "%d / %d MiB", (total-available)/1024, total/1024 }
    ' /proc/meminfo 2>/dev/null) || used=
    up=$(awk '{printf "%dd %02dh %02dm", $1/86400, ($1%86400)/3600, ($1%3600)/60}' /proc/uptime 2>/dev/null) || up=$(uptime 2>/dev/null) || up=
    if (( screen )); then
        printf '\033[38;2;112;112;112m\033[48;2;0;0;0m\033[2J\033[%d;1H' "$row"
        row=$((row % 4 + 1))
    fi
    printf 'Oria Pocket Server\n\n'
    printf '  Hostname      %s\n' "$host_name"
    printf '  LAN IPv4      %s\n' "${lan:-unavailable}"
    if (( with_tailscale )); then
        printf '  Tailscale     userspace-networking\n'
        printf '  Tailscale IP  %s\n' "${tail:-pending login or daemon startup}"
        if [[ -n $tail ]]; then printf '  SSH           ssh -p 22 %s@%s\n' "$ssh_user" "$tail"; fi
        printf '  Login         From a shell with access to this socket, run:\n'
        printf '                tailscale --socket=%q up --ssh\n' "$tailscale_socket"
        printf '                Open the https://login.tailscale.com/a/... link if prompted.\n'
    else
        printf '  Tailscale IP  %s\n' "${tail:-see Android Tailscale app}"
        printf '  SSH           ssh -p %s %s@%s\n' "$ssh_port" "$ssh_user" "${tail:-${lan:-HOST}}"
    fi
    if (( with_vnc )); then printf '  VNC           127.0.0.1:%s via SSH tunnel\n' "$vnc_port"; fi
    printf '  RAM           %s\n  Uptime        %s\n\n' "${used:-unavailable}" "${up:-unavailable}"
    if (( snapshot )); then printf '  Read-only check. Ctrl+C stops a live session.\n'
    else printf '  Ctrl+C stops services started by this launcher.\n'; fi
}

if (( snapshot )); then render_status; exit 0; fi

# Check the actual protocol on the requested port, including pre-existing sshd.
listens_as() {
    local port=$1 prefix=$2 banner
    { IFS= read -r -t 1 banner <&3 && [[ $banner == "$prefix"* ]]; } \
        2>/dev/null 3<>"/dev/tcp/127.0.0.1/$port"
}

ssh_pid=
vnc_pid=
tailscale_pid=
sleep_pid=
wake_locked=0
screen_active=0
log_dir=$(mktemp -d)
cleanup() {
    local pid
    for pid in "$sleep_pid" "$vnc_pid" "$ssh_pid" "$tailscale_pid"; do
        if [[ -n $pid ]]; then kill "$pid" 2>/dev/null || true; fi
    done
    for pid in "$sleep_pid" "$vnc_pid" "$ssh_pid" "$tailscale_pid"; do
        if [[ -n $pid ]]; then wait "$pid" 2>/dev/null || true; fi
    done
    if (( screen_active )); then printf '\033[0m\033[?25h\033[?1049l'; fi
    if (( wake_locked )); then termux-wake-unlock >/dev/null 2>&1 || true; fi
    rm -rf -- "$log_dir"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

await_listener() {
    local pid=$1 port=$2 prefix=$3 log=$4 attempt
    for ((attempt=0; attempt<25; attempt++)); do
        kill -0 "$pid" 2>/dev/null || break
        if listens_as "$port" "$prefix"; then return; fi
        sleep 0.2
    done
    cat "$log" >&2
    die "Could not start $prefix on port $port."
}

if (( with_tailscale )); then
    command -v tailscale >/dev/null && command -v tailscaled >/dev/null ||
        die 'Install the tailscale package in this environment first.'
    mkdir -p -m 700 -- "$tailscale_state_dir" "$tailscale_run_dir" ||
        die 'Run with permission to write the Tailscale state and socket directories.'
    # Keep concurrent launcher invocations from sharing a state file or socket.
    exec 9>"$tailscale_state_dir/home-server.lock"
    flock -n 9 || die 'Tailscale startup is locked by another home-server session (requires flock).'
    if [[ -S $tailscale_socket ]] && "${tailscale_cli[@]}" status --json >/dev/null 2>&1; then
        die "A Tailscale daemon already uses $tailscale_socket. Stop it before starting this session."
    fi
    tailscaled --tun=userspace-networking --state="$tailscale_state_dir/tailscaled.state" \
        --socket="$tailscale_socket" >"$log_dir/tailscale" 2>&1 &
    tailscale_pid=$!
    for ((attempt=0; attempt<25; attempt++)); do
        kill -0 "$tailscale_pid" 2>/dev/null || break
        if [[ -S $tailscale_socket ]] && "${tailscale_cli[@]}" status --json >/dev/null 2>&1; then break; fi
        sleep 0.2
    done
    if (( attempt == 25 )) || ! kill -0 "$tailscale_pid" 2>/dev/null; then
        cat "$log_dir/tailscale" >&2
        die 'Could not start the userspace Tailscale daemon.'
    fi
elif ! listens_as "$ssh_port" SSH-; then
    sshd_bin=$(command -v sshd) || die 'Install OpenSSH in Termux with pkg install openssh.'
    "$sshd_bin" -D -e -p "$ssh_port" -o AuthenticationMethods=publickey \
        >"$log_dir/ssh" 2>&1 &
    ssh_pid=$!
    await_listener "$ssh_pid" "$ssh_port" SSH- "$log_dir/ssh"
fi

if (( with_vnc )); then
    vnc_bin=$(command -v Xvnc || command -v Xtigervnc) ||
        die 'Install TigerVNC in Termux with pkg install x11-repo && pkg install tigervnc.'
    vnc_password=${XDG_CONFIG_HOME:-$HOME/.config}/tigervnc/passwd
    [[ -s $vnc_password ]] || die "Create a VNC password first with vncpasswd \"$vnc_password\"."
    if listens_as "$vnc_port" RFB; then die "A VNC server is already listening on port $vnc_port."; fi
    "$vnc_bin" :1 -localhost -interface 127.0.0.1 -UseIPv6=0 -rfbport "$vnc_port" \
        -SecurityTypes VncAuth -PasswordFile "$vnc_password" -nolisten tcp \
        >"$log_dir/vnc" 2>&1 &
    vnc_pid=$!
    await_listener "$vnc_pid" "$vnc_port" RFB "$log_dir/vnc"
fi

if command -v termux-wake-lock >/dev/null && command -v termux-wake-unlock >/dev/null; then
    if termux-wake-lock; then wake_locked=1; else printf 'Could not acquire Termux wake lock.\n' >&2; fi
fi
if (( screen )); then
    screen_active=1
    printf '\033[?1049h\033[?25l'
fi
render_status
while :; do
    sleep 30 &
    sleep_pid=$!
    wait "$sleep_pid"
    sleep_pid=
    if [[ -n $ssh_pid ]] && ! kill -0 "$ssh_pid" 2>/dev/null; then
        cat "$log_dir/ssh" >&2
        die 'The SSH listener stopped.'
    fi
    if [[ -n $vnc_pid ]] && ! kill -0 "$vnc_pid" 2>/dev/null; then
        cat "$log_dir/vnc" >&2
        die 'The VNC listener stopped.'
    fi
    if [[ -n $tailscale_pid ]] && ! kill -0 "$tailscale_pid" 2>/dev/null; then
        cat "$log_dir/tailscale" >&2
        die 'The userspace Tailscale daemon stopped.'
    fi
    if (( screen )); then render_status; fi
done
