#!/bin/bash
# Vendor adapters. Legacy callers use the same state checks and prompts as the menu.
set -eo pipefail
export OMARCHY_PATH="/root/.local/share/omarchy"
export PATH="/usr/local/bin:$OMARCHY_PATH/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin"
export LANG=C.UTF-8 LC_ALL=C.UTF-8 UV_LINK_MODE=copy
if [[ ${1:-} != --adapter ]]; then
    exec python3 /usr/local/bin/omarchy-software.py run "${1:-}"
fi
shift
KEY="${1:-}"
case "$KEY" in
    install.ai.desktop.*) KEY="install.ai.${KEY#install.ai.desktop.}" ;;
esac
case "$KEY" in
    install.ai.cc-switch|install.ai.chatgpt|install.ai.claude|install.ai.hermes|install.webapp|install.browser.playwright|install.browser.firefox-playwright|install.browser.firefox|install.service.tailscale|install.editor.vscode) ;;
    *) echo "没有可用的安装方式，未执行任何安装。" >&2; exit 2 ;;
esac
# The Python caller supplies a single y only after interactive consent.
read -r -p "确认执行 $KEY？[y/N] " answer && [[ $answer = y ]] || exit 130
[[ $(dpkg --print-architecture) == arm64 ]] && grep -qx VERSION_CODENAME=noble /etc/os-release || {
    echo "需要 Ubuntu Noble ARM64 容器" >&2
    exit 1
}
APP_DIR="/root/.local/share/applications"
ICON_DIR="/root/.local/share/icons/hicolor/256x256/apps"
mkdir -p "$APP_DIR"

ensure_dns() {
    # PRoot images can occasionally inherit a dangling systemd-resolved symlink after APT updates.
    if [[ -L /etc/resolv.conf && ! -e /etc/resolv.conf ]] || [[ ! -s /etc/resolv.conf ]]; then
        rm -f /etc/resolv.conf 2>/dev/null || true
        printf 'nameserver 223.5.5.5\nnameserver 119.29.29.29\nnameserver 8.8.8.8\nnameserver 1.1.1.1\n' > /etc/resolv.conf 2>/dev/null || true
    fi
}

detect_local_proxy() {
    # Respect an explicitly configured proxy; otherwise probe common Android/Omarchy local HTTP proxy ports
    # and verify the port actually proxies HTTPS traffic before exporting it (avoids dead/SOCKS-only ports).
    if [[ -n "${http_proxy:-}${https_proxy:-}${HTTP_PROXY:-}${HTTPS_PROXY:-}" ]]; then
        return 0
    fi
    local port
    for port in 18888 7890 7897 10809 10808; do
        if timeout 0.2 bash -c "</dev/tcp/127.0.0.1/$port" 2>/dev/null; then
            if curl -fsS --max-time 2 --proxy "http://127.0.0.1:$port" -o /dev/null "https://github.com/robots.txt" 2>/dev/null; then
                export http_proxy="http://127.0.0.1:$port"
                export https_proxy="http://127.0.0.1:$port"
                export HTTP_PROXY="http://127.0.0.1:$port"
                export HTTPS_PROXY="http://127.0.0.1:$port"
                export no_proxy="127.0.0.1,localhost"
                export NO_PROXY="127.0.0.1,localhost"
                echo "已自动检测到可用本地代理 127.0.0.1:$port，正在加速下载..."
                return 0
            fi
        fi
    done
}

case "$KEY" in
    install.webapp) ;;
    *) detect_local_proxy ;;
esac

ensure_apt_updated() {
    if [[ $# == 2 ]]; then
        [[ $(dpkg-deb -f "$1" Package) == "$2" && $(dpkg-deb -f "$1" Architecture) == arm64 ]] || {
            echo "下载的 DEB 身份或架构不符，已停止。" >&2
            exit 1
        }
    fi
    if [[ $KEY != install.webapp ]]; then ensure_dns; fi
    case "$KEY" in
        install.ai.hermes|install.webapp|install.service.tailscale|install.browser.*)
            return 0
            ;;
    esac
    if [ -z "$(ls -A /var/lib/apt/lists 2>/dev/null | grep -v '^partial$\|^auxfiles$\|^lock$')" ]; then
        echo "正在更新 APT 软件源索引..."
        DEBIAN_FRONTEND=noninteractive apt-get -o APT::Update::Error-Mode=any update
    fi
}

write_launcher() (
    # Avoid hard-link emulation in PRoot. Noclobber never replaces a user entry.
    local target="$1"
    if [[ -e $target || -L $target ]]; then
        echo "保留已有入口: $target" >&2
        return 1
    fi
    set -o noclobber
    cat > "$target"
    chmod 755 "$target"
)

install_webapp_desktop() {
    local name="$1"
    if [[ "$name" == */* || "$name" == *$'\n'* || -z "$name" ]]; then
        echo "应用名称不能含路径或换行" >&2
        return 1
    fi
    local url="$2"
    if [[ "$url" == *$'\n'* || "$url" == *$'\r'* ]]; then
        echo "网页地址不能含换行" >&2
        return 1
    fi
    local exec_url
    # Desktop Entry quoting has two layers: argument quoting, then string
    # backslash escaping. Percent signs are literal field-code escapes.
    exec_url=$(python3 - "$url" <<'PY'
import sys
value = sys.argv[1].replace('%', '%%')
for character in ('\\', '"', '`', '$'):
    value = value.replace(character, '\\' + character)
print('"' + value.replace('\\', '\\\\') + '"')
PY
)
    local icon_name="$3"
    local icon_src="$OMARCHY_PATH/applications/icons/${icon_name}.png"
    local icon_dest="$ICON_DIR/${icon_name}.png"

    echo "正在为 $name 创建独立桌面应用 (WebApp)..."
    if [[ -f "$icon_src" ]]; then
        mkdir -p "$ICON_DIR"
        [[ -e "$icon_dest" || -L "$icon_dest" ]] || cp -n "$icon_src" "$icon_dest"
    else
        icon_dest="web-browser"
    fi

    write_launcher "$APP_DIR/${name}.desktop" << EOF
[Desktop Entry]
Version=1.0
Name=$name
Comment=$name (Omarchy App)
Exec=/usr/local/bin/omarchy-launch-webapp $exec_url
Icon=$icon_dest
Terminal=false
Type=Application
Categories=Network;Utility;
StartupNotify=true
EOF
    echo ""
    echo "✓ $name 已安装完成！"
    echo "  -> 已添加到应用网格 (Super + Space)。"
}

install_pocket_server_packages() (
    export DEBIAN_FRONTEND=noninteractive
    # Serialize this install so one invocation cannot remove another's guard.
    mkdir -p /run/lock
    exec 9>/run/lock/omarchy-pocket-server-install.lock
    flock -x 9
    policy=/usr/sbin/policy-rc.d
    key=/usr/share/keyrings/tailscale-archive-keyring.gpg
    source=/etc/apt/sources.list.d/tailscale.list
    policy_owned=0
    staged=$(mktemp -d)
    trap 'rm -rf -- "$staged"; if (( policy_owned )); then rm -f -- "$policy"; fi' EXIT
    if [[ ! -e $policy && ! -L $policy ]]; then
        (umask 022; set -o noclobber; printf '#!/bin/sh\nexit 101\n' > "$policy")
        policy_owned=1
        chmod 755 "$policy"
    fi
    for service in ssh tailscaled; do
        for action in start restart; do
            status=0
            "$policy" "$service" "$action" >/dev/null 2>&1 || status=$?
            if [[ $status != 101 ]]; then
                echo "policy-rc.d 必须阻止 $service $action，已取消安装。" >&2
                exit 1
            fi
        done
    done

    mkdir -p /usr/share/keyrings
    line="deb [signed-by=$key] https://pkgs.tailscale.com/stable/ubuntu noble main"
    if [[ ! -e $key && ! -L $key && ! -e $source && ! -L $source ]]; then
        curl -fsSL --proto '=https' --proto-redir '=https' \
            https://pkgs.tailscale.com/stable/ubuntu/noble.noarmor.gpg -o "$staged/tailscale.gpg"
        install -m644 "$staged/tailscale.gpg" "$key"
        printf '%s\n' "$line" > "$source"
    elif [[ ! -s $key || -L $key || ! -f $source || -L $source || $(cat "$source") != "$line" ]]; then
        echo "保留已有 Tailscale 配置，请检查现有软件源。" >&2
        exit 1
    fi
    apt-get -o APT::Update::Error-Mode=any update
    apt-get install -y --no-install-recommends openssh-client openssh-server wayvnc tailscale --no-remove
)

ensure_apt_updated

case "$KEY" in
    install.ai.cc-switch)
        echo "正在从 GitHub Releases 下载最新版 CC Switch (ARM64 .deb)..."
        if ! CC_RELEASE_URL=$(curl -fsSLI -o /dev/null -w '%{url_effective}' "https://github.com/farion1231/cc-switch/releases/latest"); then
            echo "无法解析 CC Switch 最新版本；停止安装，请检查本次请求的网络或代理。" >&2
            exit 1
        fi
        case "$CC_RELEASE_URL" in
            https://github.com/farion1231/cc-switch/releases/tag/v*) ;;
            *) echo "CC Switch 版本跳转地址异常；停止安装。" >&2; exit 1 ;;
        esac
        CC_TAG="${CC_RELEASE_URL##*/}"
        if [[ ! "$CC_TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z]+([.-][0-9A-Za-z]+)*)?$ ]]; then
            echo "CC Switch 版本号格式异常；停止安装。" >&2
            exit 1
        fi
        CC_VER="${CC_TAG#v}"
        echo "检测到最新版本: v${CC_VER}"
        stage=$(mktemp -d)
        trap 'rm -f -- "$stage/cc-switch_arm64.deb"; rmdir "$stage"' EXIT
        curl --proto '=https' --proto-redir '=https' -fSL -o "$stage/cc-switch_arm64.deb" "https://github.com/farion1231/cc-switch/releases/download/v${CC_VER}/CC-Switch-v${CC_VER}-Linux-arm64.deb"
        ensure_apt_updated "$stage/cc-switch_arm64.deb" cc-switch
        DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "$stage/cc-switch_arm64.deb" --no-remove
        echo "✓ CC Switch v${CC_VER} (ARM64) 已安装完成！已添加到应用网格 (Super + Space)。"
        ;;
    install.ai.chatgpt)
        echo "正在安装 OpenAI 官方原生 ARM64 ChatGPT / Codex Desktop (.deb)..."
        stage=$(mktemp -d)
        trap 'rm -f -- "$stage/chatgpt_arm64.deb"; rmdir "$stage"' EXIT
        curl --proto '=https' --proto-redir '=https' -fSL -o "$stage/chatgpt_arm64.deb" "https://persistent.oaistatic.com/codex-app-prod/linux/deb/latest/chatgpt_arm64.deb"
        ensure_apt_updated "$stage/chatgpt_arm64.deb" chatgpt
        DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "$stage/chatgpt_arm64.deb" --no-remove
        echo "✓ 官方原生 ARM64 Codex / ChatGPT Desktop 已安装完成！"
        ;;
    install.ai.claude)
        echo "正在安装官方原生 ARM64 Claude Desktop (.deb)..."
        mkdir -p /usr/share/keyrings
        key=/usr/share/keyrings/claude-desktop-archive-keyring.asc
        source=/etc/apt/sources.list.d/claude-desktop.list
        line="deb [arch=amd64,arm64 signed-by=$key] https://downloads.claude.ai/claude-desktop/apt/stable stable main"
        if [[ ! -e $key && ! -L $key && ! -e $source && ! -L $source ]]; then
            stage=$(mktemp -d)
            trap 'rm -f -- "$stage/key.asc"; rmdir "$stage"' EXIT
            curl --proto '=https' --proto-redir '=https' -fsSL https://downloads.claude.ai/claude-desktop/key.asc -o "$stage/key.asc"
            install -m644 "$stage/key.asc" "$key"
            printf '%s\n' "$line" > "$source"
        elif [[ ! -s $key || -L $key || ! -f $source || -L $source || $(cat "$source") != "$line" ]]; then
            echo "保留现有 Claude 软件源和密钥，请通过 APT 管理该软件包。" >&2
            exit 1
        fi
        DEBIAN_FRONTEND=noninteractive apt-get -o APT::Update::Error-Mode=any -o Dir::Etc::sourcelist="sources.list.d/claude-desktop.list" -o Dir::Etc::sourceparts="-" -o APT::Get::List-Cleanup="0" update
        DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends claude-desktop --no-remove
        ensure_dns
        echo "✓ 官方原生 ARM64 Claude Desktop 已安装完成！"
        ;;
    install.ai.hermes)
        /usr/local/bin/omarchy-install-hermes
        ;;
    install.browser.firefox)
        /usr/local/bin/omarchy-install-firefox
        write_launcher "$APP_DIR/Firefox.desktop" <<'EOF'
[Desktop Entry]
Name=Firefox (Mozilla)
Comment=Mozilla Firefox DEB, separate from Playwright's patched Firefox
Exec=/usr/local/bin/omarchy-firefox %U
Icon=firefox
Terminal=false
Type=Application
Categories=Network;WebBrowser;
EOF
        echo "✓ Mozilla Firefox DEB 已安装；这不是 Playwright 的 Firefox 引擎。首次启动仍需验证本机兼容性。"
        ;;
    install.browser.playwright)
        /usr/local/bin/omarchy-install-playwright-browser chromium
        ;;
    install.browser.firefox-playwright)
        /usr/local/bin/omarchy-install-playwright-browser firefox
        ;;
    install.editor.vscode)
        echo "正在下载微软官方 ARM64 VSCode (.deb)..."
        stage=$(mktemp -d)
        trap 'rm -f -- "$stage/vscode-arm64.deb"; rmdir "$stage"' EXIT
        curl --proto '=https' --proto-redir '=https' -fSL -o "$stage/vscode-arm64.deb" "https://code.visualstudio.com/sha/download?build=stable&os=linux-deb-arm64"
        ensure_apt_updated "$stage/vscode-arm64.deb" code
        DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "$stage/vscode-arm64.deb" --no-remove
        ensure_dns
        echo "✓ VSCode (ARM64) 安装完成！已添加到应用网格 (Super + Space)。"
        ;;
    install.service.tailscale)
        echo "正在安装 Pocket Server 所需的 OpenSSH、WayVNC 和 Tailscale..."
        install_pocket_server_packages
        echo "在 Omarchy 桌面终端启动 Pocket Server，然后按屏幕提示登录 Tailscale："
        echo "   omarchy-pocket-server --with-tailscale --with-vnc"
        ;;
    install.webapp)
        [[ $# == 3 && ( $3 == https://* || $3 == http://* ) ]] || exit 2
        install_webapp_desktop "$2" "$3" web-browser
        ;;
esac
case "$KEY" in
    install.ai.cc-switch|install.ai.chatgpt|install.ai.claude|install.editor.vscode)
        /usr/local/bin/omarchy-fix-desktops
        ;;
esac
