#!/usr/bin/env bash
# ============================================================================
# omarchy-android — Unified Installer (Root chroot + Non-Root proot-distro)
# Usage:
#   ./install.sh                  # Auto-detect Root (chroot) or Non-Root (proot)
#   ./install.sh --mode chroot    # Force Root native chroot mode
#   ./install.sh --mode proot     # Force Non-Root Termux proot-distro mode
#   ./install.sh --with-ai        # Also install AI Desktop Suite (CC Switch / Claude / Codex / Hermes)
# ============================================================================
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="auto"
WITH_AI=0
ROOT_ARGS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) MODE="${2:-auto}"; shift 2 ;;
    --inspect|--dry-run) ROOT_ARGS+=("$1"); shift ;;
    --image) ROOT_ARGS+=("$1" "${2:?missing image}"); shift 2 ;;
    --with-ai) WITH_AI=1; shift ;;
    -h|--help)
      echo "Usage: $0 [--mode auto|chroot|proot] [--with-ai] [--inspect|--dry-run] [--image FILE]"
      exit 0
      ;;
    *) echo "Unknown arg: $1"; exit 1 ;;
  esac
done

case "$MODE" in auto|chroot|proot) ;; *) echo "Invalid mode: $MODE" >&2; exit 2;; esac
if [[ "$MODE" == "auto" ]]; then
  if [[ "$(id -u)" -eq 0 ]] || { command -v su >/dev/null 2>&1 && su -c id >/dev/null 2>&1; }; then
    MODE="chroot"
  else
    MODE="proot"
  fi
fi

echo "============================================================"
echo "  Omarchy on Android (Wayland Sway + Ubuntu 24.04 ARM64)"
echo "  Selected Runtime Mode : $MODE"
echo "  Install AI Suite      : $([[ $WITH_AI -eq 1 ]] && echo YES || echo NO)"
echo "============================================================"

if [[ "$MODE" == "chroot" ]]; then
  if (( WITH_AI )) && [[ " ${ROOT_ARGS[*]} " == *" --inspect "* || " ${ROOT_ARGS[*]} " == *" --dry-run "* ]]; then
    echo '--with-ai requires a real installation' >&2
    exit 2
  fi
  if [[ $(id -u) != 0 && " ${ROOT_ARGS[*]} " != *" --inspect "* ]]; then
    command -v su >/dev/null || { echo "Android root is required." >&2; exit 1; }
    # Preserve the Termux tool search path while elevating only this install.
    printf -v elevated '%q ' "$(command -v bash)" "$REPO_DIR/install.sh" --mode chroot "${ROOT_ARGS[@]}"
    if (( WITH_AI )); then elevated+=' --with-ai'; fi
    printf -v tool_path '%q' "$PATH"
    exec su -c "export PATH=$tool_path; exec $elevated"
  fi
  sh "$REPO_DIR/runtime/chroot/install-clean.sh" "${ROOT_ARGS[@]}"
  if (( WITH_AI )); then
    for app in claude chatgpt hermes; do
      /data/omarchy-chroot/ubuntu-chroot.sh /usr/local/bin/omarchy-installer.sh "install.ai.$app" "$app"
    done
  fi
else
  (( ${#ROOT_ARGS[@]} == 0 )) || { echo "Image options require chroot mode" >&2; exit 2; }
  : "${PREFIX:?Run the PRoot installer in Termux}"
  guest=omarchy-noble
  runtime="${TERMUX__PREFIX:-$PREFIX}/var/lib/proot-distro"
  container="$runtime/containers/$guest"
  launcher="$HOME/start-omarchy-noble.sh"
  proot="$REPO_DIR/runtime/proot"

  echo "[1/3] Checking the dedicated Termux environment ..."
  # login automatically migrates legacy roots. Never probe or adopt another
  # container by logging in. Leave both layouts of the old 'ubuntu' untouched.
  legacy="$runtime/installed-rootfs/$guest"
  if [[ -e "$legacy" || -L "$legacy" ]]; then
    echo "Existing legacy $guest found. Back it up and resolve the name conflict first." >&2
    exit 1
  fi
  pkg update -y
  pkg install -y x11-repo
  pkg install -y termux-x11-nightly sway pulseaudio proot-distro chromium git curl python util-linux
  pkg install -y openssh tailscale || pkg install -y openssh || true
  exec 9>>"$PREFIX/tmp/omarchy-noble.lock"
  flock -n 9 || { echo "Stop the running Omarchy session or installer first." >&2; exit 1; }
  python3 "$proot/deploy.py" check "$container" "$launcher"

  echo "[2/3] Installing Ubuntu 24.04 ARM64 ..."
  fresh=0
  if [[ ! -d "$container" ]]; then
    proot-distro install ubuntu:24.04 --architecture aarch64 --name "$guest"
    fresh=1
    [[ -d "$container/rootfs" ]] || { echo "Expected proot-distro 5.x storage layout." >&2; exit 1; }
  fi
  proot-distro login "$guest" -- /bin/bash -ec '
    . /etc/os-release
    [[ "$ID" == ubuntu && "$VERSION_ID" == 24.04 && "$VERSION_CODENAME" == noble &&
       "$(dpkg --print-architecture)" == arm64 ]] ||
      { echo "Expected Ubuntu 24.04 (noble) arm64" >&2; exit 1; }
  '
  if (( fresh )); then
    python3 "$proot/deploy.py" own "$container" "$launcher"
  fi

  echo "[3/3] Provisioning desktop applications and Omarchy ..."
  proot-distro login "$guest" -- /bin/bash -e -o pipefail -c '
    export DEBIAN_FRONTEND=noninteractive
    apt-get -o APT::Update::Error-Mode=any update -qq
    apt-get --no-remove -o Dpkg::Options::=--force-confold install -y --no-install-recommends ca-certificates dbus sway waybar wofi swaybg mako-notifier alacritty thunar neovim tmux btop fzf ripgrep fd-find jq \
      imv zathura zathura-pdf-poppler mpv wl-clipboard wtype \
      git gh curl wget unzip zstd locales webp imagemagick \
      python3-gi gir1.2-gtk-3.0 gir1.2-gdkpixbuf-2.0 gir1.2-gtklayershell-0.1 gir1.2-webkit2-4.1 papirus-icon-theme librsvg2-common \
      grim slurp \
      fcitx5 fcitx5-chinese-addons fcitx5-frontend-gtk3 fcitx5-frontend-gtk4 fcitx5-frontend-qt5
    sed -i "s/# zh_CN.UTF-8 UTF-8/zh_CN.UTF-8 UTF-8/" /etc/locale.gen
    locale-gen zh_CN.UTF-8 >/dev/null
    if ! command -v lazygit >/dev/null 2>&1; then
      archive=$(mktemp)
      if curl -fsSL https://github.com/jesseduffield/lazygit/releases/download/v0.69.0/lazygit_0.69.0_linux_arm64.tar.gz -o "$archive" &&
          echo "ab0770a6fc15f30642f0840b7fa36c50f718b153c4c1d5f81516249b8b3f6f93  $archive" | sha256sum -c -; then
        tar -xzf "$archive" -C /usr/local/bin lazygit
      else
        echo "Optional lazygit download unavailable." >&2
      fi
      rm -f "$archive"
    fi
    OMARCHY_DIR=/root/.local/share/omarchy
    mkdir -p /root/.local/share/applications /root/.local/share/icons/hicolor/256x256/apps /usr/share/pixmaps
    if [[ ! -e "$OMARCHY_DIR" && ! -L "$OMARCHY_DIR" ]]; then
      incoming=$(mktemp -d /root/.local/share/.omarchy.XXXXXX)
      git init "$incoming"
      git -C "$incoming" fetch --depth 1 https://github.com/omacom/omarchy.git 9cf54d3968224fa84cb3e8e8c326b62a0f6f4a6c
      git -C "$incoming" checkout --detach FETCH_HEAD
      mv -T "$incoming" "$OMARCHY_DIR"
    fi
    test -s "$OMARCHY_DIR/themes/tokyo-night/colors.toml"
    for app in Chromium lazygit; do
      target="/root/.local/share/applications/$app.desktop"
      [[ ! -e "$target" && ! -L "$target" ]] || continue
      if [[ "$app" == Chromium ]]; then
        command="/usr/local/bin/omarchy-chromium %U"
        category=Network
      else
        command -v lazygit >/dev/null || continue
        command="alacritty -e lazygit"
        category=Development
      fi
      printf "[Desktop Entry]\nName=%s\nExec=%s\nIcon=%s\nTerminal=false\nType=Application\nCategories=%s;\n" \
        "$app" "$command" "${app,,}" "$category" > "$target"
    done
    copy_icon() { [[ -e "$2" || -L "$2" ]] || cp "$1" "$2"; }
    shopt -s nullglob
    for ic in "$OMARCHY_DIR"/applications/icons/*.png; do
      b=$(basename "$ic")
      low=$(echo "$b" | tr "[:upper:]" "[:lower:]" | tr " " "-")
      copy_icon "$ic" "/root/.local/share/icons/hicolor/256x256/apps/$b"
      copy_icon "$ic" "/root/.local/share/icons/hicolor/256x256/apps/$low"
      copy_icon "$ic" "/usr/share/pixmaps/$low"
    done
    for f in "$OMARCHY_DIR"/applications/*.desktop; do
      b=$(basename "$f")
      case "$b" in
        "foot.desktop"|"Activity Monitor.desktop"|"Game Vibes.desktop"|"Herdr.desktop"|omarchy-*.desktop) continue ;;
      esac
      target="/root/.local/share/applications/$b"
      [[ ! -e "$target" && ! -L "$target" ]] || continue
      sed -e "s|^Exec=omarchy-launch-webapp |Exec=/usr/local/bin/omarchy-launch-webapp |" \
          -e "s|^Exec=omarchy-webapp-handler-hey.*|Exec=/usr/local/bin/omarchy-launch-webapp https://app.hey.com/|" \
          -e "s|^Exec=omarchy-webapp-handler-zoom.*|Exec=/usr/local/bin/omarchy-launch-webapp https://app.zoom.us/wc|" "$f" > "$target"
    done
  '
  proot-distro login "$guest" -- bash -s < "$REPO_DIR/runtime/install-network-tools.sh" ||
    echo "Optional Ubuntu networking setup was skipped." >&2

  stage=$(mktemp -d "$PREFIX/tmp/omarchy-core.XXXXXX")
  trap 'rm -rf -- "$stage"' EXIT
  bash "$REPO_DIR/scripts/stage-core.sh" "$stage"
  # External Termux has no desktop DEB. Seed its offline cache and the
  # standalone downloader's manifest without claiming the DEB's private path.
  mkdir -p "$stage/usr/local/config" "$stage/root/.local/share/omarchy/theme-backgrounds"
  install -m644 "$REPO_DIR/core/config/theme-backgrounds.json" "$stage/usr/local/config/"
  cp -R "$REPO_DIR/core/config/backgrounds/." "$stage/root/.local/share/omarchy/theme-backgrounds/"
  mkdir -p "$stage/etc/apt/apt.conf.d"
  echo 'DPkg::Post-Invoke { "/usr/local/bin/omarchy-fix-desktops || true"; };' > "$stage/etc/apt/apt.conf.d/99-omarchy-desktop-guard"
  python3 "$proot/deploy.py" publish "$container" "$launcher" "$stage"
  echo "Done! Run ~/start-omarchy-noble.sh in Termux. Leave the session open while using the desktop."
fi
