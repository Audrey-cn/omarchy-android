#!/usr/bin/env python3
"""Local software routes for Ubuntu ARM64. Never evaluate upstream menu commands."""

import argparse
import functools
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from urllib.parse import urlsplit

BIN = Path(__file__).resolve().parent
APPS = Path("/root/.local/share/applications")
STATUS = Path("/var/lib/dpkg/status")
BASE = Path("/usr/share/doc/omarchy-image/packages.tsv")
LISTS = Path("/var/lib/apt/lists")
APT_RECOVERY = Path("/var/lib/omarchy-android/removed-packages")
BACKGROUNDS = Path("/usr/lib/omarchy-android/desktop/defaults/theme-backgrounds.json")
# Official Linux ARM64 binary assets only. Review size and SHA-256 with the
# publisher's release metadata when updating. No package manager hooks or installers.
CLI_HOME = Path("/opt/omarchy-android/cli")
CLI_BIN = Path("/usr/local/bin")
CLI = {
    "ai.cli.claude": ("Claude Code", "claude", "2.1.352", 343139912,
        "https://storage.googleapis.com/claude-code-dist-86c565f3-f756-42ad-8dfa-d59b1c096819/"
        "claude-code-releases/2.1.352/linux-arm64/claude",
        "c8cb45c2b0d99c8ff8c8d5c82bee3164a367da500de74635afb656278edf8588"),
    "development.zig": ("Zig", "zig", "0.15.2", 49471996,
        "https://ziglang.org/download/0.15.2/zig-aarch64-linux-0.15.2.tar.xz",
        "958ed7d1e00d0ea76590d27666efbf7a932281b3d7ba0c6b01b0ff26498f667f"),
    "ai.cli.codex": ("Codex CLI", "codex", "rust-v0.180.0", 165824016,
        "https://github.com/openai/codex/releases/download/rust-v0.180.0/codex-npm-linux-arm64-0.180.0.tgz",
        "c023b0091a4ecbd300f3dccdda38c65b325149569afd3b23878a151ee6372c12"),
    "ai.cli.copilot": ("GitHub Copilot CLI", "copilot", "v1.0.129", 182604262,
        "https://github.com/github/copilot-cli/releases/download/v1.0.129/copilot-linux-arm64.tar.gz",
        "cf54443fc1a324fa72eb1a5a94f22f622252b54bf43af7c9d8e892f155ea6701"),
    "ai.cli.opencode": ("OpenCode CLI", "opencode", "v2.6.7", 127608651,
        "https://github.com/anomalyco/opencode/releases/download/v2.6.7/opencode-linux-arm64.tar.gz",
        "0dfa90d9c80b232d017b6d14432306e47ed491eb9e99efdf2a8c2b4e261ee184"),
    "ai.cli.crush": ("Crush", "crush", "v1.2.1", 30723445,
        "https://github.com/charmbracelet/crush/releases/download/v1.2.1/crush_1.2.1_Linux_arm64.tar.gz",
        "988af6b6c4919405dd599a90b8c7abe51bfc1466cb4cc2fa5589dc43d1055207"),
    "ai.cli.kimi": ("Kimi CLI", "kimi", "1.52.0", 92857860,
        "https://github.com/MoonshotAI/kimi-cli/releases/download/1.52.0/kimi-1.52.0-aarch64-unknown-linux-gnu.tar.gz",
        "9e06eea96273600aed485b1f0bedda95b7084db4f22cf28614fe20138933507a"),
    "cli.basecamp": ("Basecamp CLI", "basecamp", "v0.35.0", 16519890,
        "https://github.com/basecamp/basecamp-cli/releases/download/v0.35.0/basecamp_0.35.0_linux_arm64.tar.gz",
        "1130707f80a4460bae27957eb83115d8affaff9c2996468bb88bb0a01f215b66"),
    "cli.hey": ("HEY CLI", "hey", "v1.15.0", 13114204,
        "https://github.com/basecamp/hey-cli/releases/download/v1.15.0/hey_1.15.0_linux_arm64.tar.gz",
        "de177e25d069cbd01857966c770033f617bb8843ea7a5f1377a16876eecd5c23"),
    "development.javascript.bun": ("Bun", "bun", "bun-v1.5.0", 76281633,
        "https://github.com/oven-sh/bun/releases/download/bun-v1.5.0/bun-linux-aarch64.zip",
        "24f0230bcb70747cf48920197a22ba4e057d67636381a3a764b6a77f7062f159"),
    "development.javascript.deno": ("Deno", "deno", "v2.9.10", 40843093,
        "https://github.com/denoland/deno/releases/download/v2.9.10/deno-aarch64-unknown-linux-gnu.zip",
        "1bd35139f9c0834e9b79d251584109cbe645954262f6378de313dae527d98e2c"),
    "development.php.symfony": ("Symfony CLI", "symfony", "v5.23.0", 6252682,
        "https://github.com/symfony-cli/symfony-cli/releases/download/v5.23.0/symfony-cli_linux_arm64.tar.gz",
        "ab97404531df3f12f79e9d7e87c266b4bfcca323f7592773b2e7fcc48fe0e3f5"),
}
# Only the named Ubuntu package(s), not arbitrary upstream action arguments.
# These names were checked against Noble main/universe binary-arm64.
APT = {
    "cli.github": ("GitHub CLI", "gh"),
    "development.python": ("Python 3 + venv", "python3 python3-venv"),
    "development.javascript.node": ("Node.js + npm (Ubuntu)", "nodejs npm"),
    "development.clojure": ("Clojure", "clojure"),
    "development.dotnet": (".NET SDK 8", "dotnet-sdk-8.0"),
    "development.elixir.elixir": ("Elixir", "elixir"),
    "development.go": ("Go", "golang-go"),
    "development.java": ("Java JDK", "default-jdk"),
    "development.ocaml": ("OCaml", "ocaml"),
    "development.php.php": ("PHP CLI + Composer", "php-cli php-curl php-mbstring php-xml composer"),
    "development.rails": ("Ruby on Rails", "rails"),
    "development.rust": ("Rust + Cargo", "rustc cargo"),
    "development.scala": ("Scala", "scala"),
    "editor.emacs": ("Emacs (emacs-nox)", "emacs-nox"),
    "editor.vim": ("Vim", "vim"),
    "terminal.alacritty": ("Alacritty", "alacritty"),
    "terminal.foot": ("Foot", "foot"),
    "terminal.kitty": ("Kitty", "kitty"),
    "gaming.retroarch": ("RetroArch", "retroarch"),
    "gaming.lutris": ("Lutris (ARM64, no Wine)", "lutris"),
    "gaming.tools": ("MangoHud (Vulkan / OpenGL)", "mangohud"),
    "style.icons": ("Breeze Icon Theme", "breeze-icon-theme"),
}
WEB = {
    "ai.desktop.amp": ("Amp", "https://ampcode.com"),
    "ai.desktop.antigravity": ("Antigravity", "https://antigravity.google"),
    "ai.desktop.grok-bot": ("Grok", "https://grok.com"),
    "ai.desktop.perplexity": ("Perplexity", "https://www.perplexity.ai"),
    "gaming.geforce-now": ("GeForce NOW", "https://play.geforcenow.com"),
    "gaming.xbox-cloud": ("Xbox Cloud Gaming", "https://www.xbox.com/play"),
    "service.1password": ("1Password", "https://my.1password.com"),
    "service.bitwarden": ("Bitwarden", "https://vault.bitwarden.com"),
    "service.dingtalk": ("DingTalk", "https://im.dingtalk.com"),
    "service.dropbox": ("Dropbox", "https://www.dropbox.com"),
    "service.microsoft": ("Microsoft 365", "https://www.microsoft365.com"),
    "service.notion": ("Notion", "https://www.notion.so"),
    "service.once": ("ONCE", "https://once.com"),
    "service.signal": ("Signal", "https://signal.org"),
    "service.slack": ("Slack", "https://app.slack.com"),
    "service.wechat": ("WeChat", "https://wx.qq.com"),
}
PREINSTALL = (("GitHub", "https://github.com"), ("YouTube", "https://youtube.com"),
              ("ChatGPT", "https://chatgpt.com"))
DEBS = {
    "ai.desktop.cc-switch": ("CC Switch", "cc-switch"),
    "ai.desktop.chatgpt": ("ChatGPT Desktop", "chatgpt"),
    "ai.desktop.claude": ("Claude Desktop", "claude-desktop"),
    "editor.vscode": ("Visual Studio Code", "code"),
    "browser.firefox": ("Firefox (Mozilla DEB)", "firefox"),
}
FONTS = {
    "cascadia": ("Cascadia Mono", "CascadiaMono"),
    "meslo": ("Meslo LG Mono", "Meslo"),
    "maple": ("Maple Mono NF CN", "MapleMono-NF-CN"),
    "fira": ("Fira Code", "FiraCode"),
    "victor": ("Victor Mono", "VictorMono"),
    "bitstream": ("Bitstream Vera Mono", "BitstreamVeraSansMono"),
    "iosevka": ("Iosevka", "Iosevka"),
}
# The upstream tree has asymmetric install/remove submenus.
BOTH = """
ai.cli.amp ai.cli.antigravity ai.cli.claude ai.cli.codex ai.cli.copilot ai.cli.crush
ai.cli.cursor ai.cli.deepseek ai.cli.devin ai.cli.freebuff ai.cli.grok ai.cli.kilo
ai.cli.kimi ai.cli.minimax ai.cli.muse ai.cli.oh-my-pi ai.cli.ollama ai.cli.opencode
ai.cli.ori ai.cli.qwen ai.desktop.amp ai.desktop.antigravity ai.desktop.cc-switch
ai.desktop.chatgpt ai.desktop.claude ai.desktop.grok-bot ai.desktop.hermes ai.desktop.lm-studio
ai.desktop.openclaw ai.desktop.opencode ai.desktop.perplexity ai.desktop.t3-code
browser.brave browser.brave-origin browser.chrome browser.chromium browser.edge browser.firefox
browser.ladybird browser.zen cli.basecamp cli.cloudflare cli.github cli.hey cli.hunk
development.clojure development.dotnet development.elixir.elixir development.elixir.phoenix
development.go development.java development.javascript.bun development.javascript.deno
development.javascript.node development.ocaml development.php.laravel development.php.php
development.php.symfony development.python development.rails development.rust development.scala
development.zig gaming.battlenet gaming.epic gaming.geforce-now gaming.heroic gaming.lutris
gaming.minecraft gaming.moonlight gaming.retroarch gaming.steam gaming.tools gaming.vibes
gaming.xbox-cloud gaming.xbox-controllers package preinstalls service.1password service.dropbox
service.microsoft service.tailscale tui webapp windows
""".split()
INSTALL_ONLY = """
ai.desktop.herdr aur browser.chromium-agent browser.firefox-playwright browser.omarchy
browser.playwright development.docker-dbs editor.cursor editor.emacs editor.helix editor.sublime
editor.vim editor.vscode editor.zed gaming.retro-launcher service.bitwarden service.dingtalk
service.nordvpn service.notion service.once service.signal service.slack service.wechat
style.background style.font.bitstream style.font.cascadia style.font.fira style.font.iosevka
style.font.maple style.font.meslo style.font.victor style.icons style.theme
terminal.alacritty terminal.foot terminal.ghostty terminal.kitty
""".split()
REMOVE_ONLY = """
dictation.hex dictation.superwhisper dictation.voxtype factory-reset icons security.fido2
security.fingerprint security.sshd security.sudoless-docker service.ssh-agent theme
""".split()
PACKAGE = re.compile(r"[a-z0-9][a-z0-9.+-]*[a-z0-9]")
# A missing baseline must never turn the whole image into an uninstall list.
PROTECTED = {"omarchy-android-desktop", "apt", "dpkg", "python3", "alacritty", "bash", "sway", "waybar"}


def canonical(key):
    parts = key.split(".")
    if len(parts) == 3 and parts[1] == "ai":
        parts.insert(2, "cli" if parts[2] in ("ollama", "opencode") else "desktop")
    return ".".join(parts)


def noble():
    try:
        release = Path("/etc/os-release").read_text().splitlines()
    except OSError:
        return False
    return (os.uname().machine in ("aarch64", "arm64") and "ID=ubuntu" in release
            and "VERSION_CODENAME=noble" in release)


def packages():
    installed, blocked = {}, set(PROTECTED)
    try:
        content = STATUS.read_text(errors="replace")
    except OSError:
        return installed, blocked
    for block in content.split("\n\n"):
        fields = dict(re.findall(r"^([A-Za-z-]+): (.+)$", block, re.M))
        name = fields.get("Package", "")
        status = fields.get("Status", "")
        if not status.endswith(" ok installed") or not PACKAGE.fullmatch(name):
            continue
        if (status != "install ok installed" or fields.get("Essential") == "yes"
                or fields.get("Protected") == "yes" or fields.get("Priority") == "required"
                or fields.get("Architecture") not in ("all", "arm64") or name in installed):
            blocked.add(name)
        installed[name] = fields.get("Version", "")
    try:
        base = {line.split("\t")[0].split(":")[0] for line in BASE.read_text().splitlines() if "\t" in line}
    except OSError:
        base = set()
    blocked.update(base if {"apt", "dpkg", "bash"} <= base else installed)
    return installed, blocked


def safe_directory():
    try:
        for path in (APPS, *APPS.parents):
            try:
                mode = path.lstat().st_mode
            except FileNotFoundError:
                continue
            if not stat.S_ISDIR(mode):
                return False
        return True
    except OSError:
        # An unreadable directory cannot prove ownership of a shortcut.
        return False


def launcher(name):
    return APPS / (name + ".desktop")


def owned_web(name, url):
    """Recognise only intact project shortcuts, including the 1.0.36 format."""
    path = launcher(name)
    if not safe_directory() or path.is_symlink() or not path.is_file():
        return None
    try:
        if path.stat().st_size > 8192:
            return None
        data = path.read_bytes()
        lines = data.decode().splitlines()
    except (OSError, UnicodeError):
        return None
    icons = {"Amp": "ChatGPT", "Antigravity": "ChatGPT", "Grok": "X", "Perplexity": "ChatGPT",
             "1Password": "Basecamp", "Dropbox": "Basecamp", "Microsoft 365": "windows",
             "GeForce NOW": "YouTube", "Xbox Cloud Gaming": "YouTube",
             "GitHub": "GitHub", "YouTube": "YouTube", "ChatGPT": "ChatGPT"}
    icon = f"Icon=/root/.local/share/icons/hicolor/256x256/apps/{icons.get(name, '')}.png"
    if len(lines) != 10 or lines[5] not in ("Icon=web-browser", icon):
        return None
    expected = ["[Desktop Entry]", "Version=1.0", "Name=" + name, f"Comment={name} (Omarchy App)",
                f'Exec=/usr/local/bin/omarchy-launch-webapp "{url}"', lines[5], "Terminal=false",
                "Type=Application", "Categories=Network;Utility;", "StartupNotify=true"]
    return data if lines == expected else None


def has_webapps():
    if safe_directory():
        for p in APPS.glob("*.desktop"):
            if p.is_symlink() or not p.is_file() or not p.name.isprintable():
                continue
            try:
                if p.stat().st_size > 65536:
                    continue
                section = p.read_bytes().split(b"[Desktop Entry]", 1)
            except OSError:
                continue
            if len(section) == 2:
                commands = [s for s in section[1].split(b"\n[", 1)[0].splitlines() if s.startswith(b"Exec=")]
                if len(commands) == 1 and re.match(
                        rb"Exec=(?:/usr/local/bin/)?omarchy-(?:launch-webapp|webapp-handler)\s", commands[0]):
                    return True
    return False


def has(*names):
    return all(shutil.which(name) for name in names)


def adapter(name):
    path = BIN / name
    return path.is_file() and os.access(path, os.X_OK)


# Only commands already present in the guest may be offered as terminal
# launchers. The menu never accepts an arbitrary Exec string from upstream.
TERMINAL_APPS = {
    "btop": "btop", "lazygit": "Lazygit", "nvim": "Neovim",
    "htop": "htop", "vim": "Vim", "ranger": "Ranger", "ncdu": "ncdu",
}


def tui_entry(tool):
    name = TERMINAL_APPS[tool]
    path = launcher("omarchy-tui-" + tool)
    return path, (f"[Desktop Entry]\nName={name} (TUI)\nExec={tool}\nTryExec={tool}\n"
                  "Type=Application\nIcon=utilities-terminal\nTerminal=true\n"
                  "X-Omarchy-Managed=TUI\nCategories=Utility;\n").encode()


def tui_choices(remove):
    if not safe_directory():
        return []
    choices = []
    for tool in TERMINAL_APPS:
        path, data = tui_entry(tool)
        if remove:
            try:
                if (not path.is_symlink() and path.is_file() and path.stat().st_size == len(data)
                        and path.read_bytes() == data):
                    choices.append(tool)
            except OSError:
                continue
        elif has(tool) and not os.path.lexists(path):
            choices.append(tool)
    return choices


def change_tui(remove):
    tool = choose("选择终端应用", tui_choices(remove))
    path, data = tui_entry(tool)
    ask(("仅移除快捷方式 " if remove else "创建终端应用快捷方式 ") + path.name + "？")
    if tool not in tui_choices(remove):
        raise ValueError("快捷方式或应用状态已变化")
    if remove:
        path.unlink()
    else:
        APPS.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(data)


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def cli_state(slug, verify=False):
    _, tool, version, _, _, checksum = CLI[slug]
    link = CLI_BIN / tool
    target = CLI_HOME / tool
    saved = CLI_HOME / (tool + ".removed")
    if any(p.is_symlink() for d in (CLI_HOME, CLI_BIN) for p in (d, *d.parents)):
        return "conflict"
    active = os.path.lexists(target)
    if active and os.path.lexists(saved):
        return "conflict"
    if active:
        if not link.is_symlink() or os.readlink(link) != str(target / tool):
            return "conflict"
    elif os.path.lexists(link) or shutil.which(tool):
        return "external"
    elif not os.path.lexists(saved):
        return "missing"
    folder = target if active else saved
    binary = folder / tool
    receipt = folder / ".omarchy.json"
    try:
        if (folder.is_symlink() or not folder.is_dir() or binary.is_symlink() or not binary.is_file()
                or not os.access(binary, os.X_OK) or receipt.is_symlink() or not receipt.is_file()
                or receipt.stat().st_size > 1024):
            return "conflict"
        meta = json.loads(receipt.read_text())
        if (not isinstance(meta, dict) or meta.get("route") != slug or meta.get("version") != version
                or meta.get("archive") != checksum or meta.get("size") != binary.stat().st_size
                or (verify and meta.get("binary") != sha256(binary))):
            return "conflict"
    except (ValueError, OSError):
        return "conflict"
    return "active" if active else "saved"


def unpack_cli(tool, archive, folder):
    """Extract only the expected command and known support files. Never run hooks."""
    target = folder / tool
    if tool == "claude":
        archive.rename(target)
    elif zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            matches = [i for i in z.infolist() if Path(i.filename).name == tool and not i.is_dir()]
            if len(matches) != 1:
                raise ValueError("未找到唯一的命令文件")
            with z.open(matches[0]) as src, target.open("xb") as out:
                shutil.copyfileobj(src, out)
    else:
        with tarfile.open(archive, "r:*") as tar:
            for member in tar:
                path = Path(member.name)
                if not member.isfile() or path.is_absolute() or ".." in path.parts:
                    continue
                if tool == "zig" and len(path.parts) >= 3 and path.parts[1] == "lib":
                    dest = folder.joinpath(*path.parts[1:])
                elif tool == "codex" and path.parent.name == "codex-resources":
                    dest = folder / "codex-resources" / path.name
                elif path.name == tool:
                    dest = target
                else:
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                with tar.extractfile(member) as src, dest.open("xb") as out:
                    shutil.copyfileobj(src, out)
                dest.chmod(0o755 if member.mode & 0o111 else 0o644)
    with target.open("rb") as src:
        header = src.read(20)
    if not header.startswith(b"\x7fELF\x02\x01") or header[18:20] != b"\xb7\x00":
        raise ValueError("归档中不是 ARM64 Linux 命令")
    if tool == "zig" and not (folder / "lib/std/std.zig").is_file():
        raise ValueError("Zig 标准库不完整")
    target.chmod(0o755)


def change_cli(slug, remove):
    title, tool, version, size, url, digest = CLI[slug]
    link, target, saved = CLI_BIN / tool, CLI_HOME / tool, CLI_HOME / (tool + ".removed")
    state = cli_state(slug)
    if remove and state == "active":
        ask(f"移除 {title} {version} 的命令入口？安装目录保留在 {saved}，可离线恢复。")
        if cli_state(slug, verify=True) != state:
            raise ValueError("命令已变化，保留原文件")
        target.rename(saved)
        try:
            if not link.is_symlink() or os.readlink(link) != str(target / tool):
                raise ValueError("链接已变化，已停止")
            link.unlink()
        except (OSError, ValueError):
            saved.rename(target)
            raise
        return
    if remove or state not in ("missing", "saved"):
        raise ValueError("没有可安全修改的命令入口")
    if state == "saved":
        ask(f"从本地备份恢复 {title} {version}？")
        if cli_state(slug, verify=True) != state:
            raise ValueError("本地备份已变化")
        saved.rename(target)
    else:
        print(url, digest, sep="\nSHA-256 ")
        ask(f"下载并安装 {title} {version}（{size // 1048576} MiB）到 {target}？")
        if cli_state(slug) != state:
            raise ValueError("已有同名命令，已保留")
        CLI_HOME.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=CLI_HOME) as tmp:
            archive, folder = Path(tmp) / "asset", Path(tmp) / "stage"
            folder.mkdir()
            command("curl", "--proto", "=https", "--proto-redir", "=https", "--max-filesize",
                    str(size), "--retry", "2", "-fL", "-o", archive, url)
            if archive.stat().st_size != size or sha256(archive) != digest:
                raise ValueError("下载文件大小或 SHA-256 不符")
            unpack_cli(tool, archive, folder)
            meta = dict(route=slug, version=version, archive=digest, size=(folder / tool).stat().st_size,
                        binary=sha256(folder / tool))
            (folder / ".omarchy.json").write_text(json.dumps(meta))
            if cli_state(slug) != state:
                raise ValueError("安装位置已变化，已停止")
            folder.rename(target)
    try:
        link.symlink_to(target / tool)
    except OSError:
        target.rename(saved)
        raise
    print("已创建命令入口", link)


# Platform-specific limits on the remaining Arch actions. An installer must be
# reviewed independently of the similarly named web site, CLI or desktop app.
LIMITS = {
    "aur": "AUR 需要 Arch 的包管理器，Noble 仅使用已配置的 APT 软件源",
    "windows": "该 Windows 虚拟机方案依赖 KVM 与宿主设备访问，PRoot 不提供",
    "factory-reset": "上游恢复出厂依赖 Btrfs 快照，请使用 Android 维护页的备份和恢复",
    "theme": "内置主题归桌面组件所有，未提供可独立识别的外部主题卸载记录",
    "browser.brave": "官方可提供 ARM64 包，但尚未核实 PRoot 的 Chromium 沙盒，不能默认禁用沙盒",
    "browser.chromium": "内置 Chromium 128 归浏览器运行时所有，不能作为单独软件包卸载",
    "development.docker-dbs": "需要可用的 Docker 守护进程，PRoot 未提供容器运行服务",
    "development.elixir.phoenix": "Phoenix 需要单独校验 phx_new 归档和 Mix 环境，安装 Elixir 不会提供 Phoenix",
    "development.php.laravel": "Laravel 安装器需要独立的 Composer 依赖管理，不能只安装 PHP",
    "gaming.xbox-controllers": "xpadneo 依赖宿主内核模块和蓝牙设备访问，须在 Android 管理手柄",
    "gaming.vibes": "尚无经验证的 Game Vibes 包来源和可安全移除的游戏清单",
    "gaming.retro-launcher": "创建游戏入口需要已安装的 RetroArch、兼容的核心和本地游戏文件",
    "service.nordvpn": "需要 Android 的 VPN 权限和网络接口，Linux 服务不可代管",
    "service.ssh-agent": "SSH Agent 是会话进程，不卸载共享的 OpenSSH 客户端或删除密钥",
    "security.sshd": "OpenSSH 服务由 Pocket Server 管理，保留它的配置和密钥",
    "security.sudoless-docker": "PRoot 未配置 Docker 守护进程，不能以删除用户组代替",
    "security.fido2": "宿主安全密钥和登录策略不归此容器管理",
    "security.fingerprint": "指纹和解锁凭据由 Android 管理",
    "ai.desktop.hermes": "已有 Hermes 目录可能包含个人插件，缺少可逆的目录归属记录",
    "ai.desktop.openclaw": "桌面入口还需要网关与 Control UI，不能只安装 OpenClaw CLI",
    "ai.desktop.opencode": "OpenCode Desktop 的 ARM64 包尚未验证维护脚本和 PRoot 图形依赖，可单独安装 CLI",
    "ai.cli.ollama": "Ollama 还需要配套库和推理服务，目前只识别已有的 ollama 命令",
    "editor.cursor": "上游 Cursor ID 与 Grok Build 标签不相符，需确认产品与 ARM64 发行物",
    "cli.cloudflare": "Cloudflare CLI 不是 cloudflared 隧道服务，缺少经过验证的对应工具包",
}
CATEGORY_LIMITS = {
    "ai": "缺少经校验的 Linux ARM64 发行物，不运行上游安装脚本",
    "browser": "未验证该浏览器的 ARM64 安装包和 PRoot 沙盒机制",
    "editor": "未验证该编辑器的 ARM64 安装包与本桌面启动方式",
    "terminal": "没有已核实的 Noble ARM64 终端包及 Wayland 启动适配",
    "cli": "没有已核实的 Noble 软件包或固定摘要的 ARM64 命令",
    "gaming": "缺少与 ARM64 PRoot 兼容的启动器或运行支持，不能代装其他游戏",
    "dictation": "该语音输入服务没有已登记的本地安装记录，保留录音和模型数据",
}


def limitation(slug, removing):
    label = slug.rsplit(".", 1)[-1]
    note = LIMITS.get(slug)
    if not note and removing:
        note = "没有该项目专属的受管安装记录，不按相似的软件包名或快捷方式卸载"
    if not note:
        note = CATEGORY_LIMITS.get(slug.split(".", 1)[0], "操作所需组件尚不可用")
    return label + " · " + note


@functools.lru_cache(maxsize=1)
def catalog():
    """One read-only snapshot per menu process. No network, APT or user actions."""
    result = {}
    for prefix, extra in (("install.", INSTALL_ONLY), ("remove.", REMOVE_ONLY)):
        for slug in BOTH + extra:
            reason = limitation(slug, prefix == "remove.")
            result[prefix + slug] = dict(label=slug, label_en=slug, available=False, reason=reason, kind="unsupported")
    if not noble():
        for item in result.values():
            item["reason"] = "仅适用于 Ubuntu 24.04 ARM64 容器"
        return result
    installed, blocked = packages()
    apt = bool(installed) and has("apt-get", "apt-cache", "dpkg")
    indexed = any(LISTS.glob("*_Packages*"))
    apt_zh = "（Ubuntu 软件包）" if indexed else "（需联网刷新 APT）"
    apt_en = " (Ubuntu packages)" if indexed else " (refresh APT first)"
    shell = adapter("omarchy-installer.sh")
    web = shell and safe_directory() and adapter("omarchy-launch-webapp") and adapter("omarchy-browser")

    def add(key, zh, en, kind, enabled=True, reason="缺少运行依赖"):
        if key not in result:
            return
        result[key] = dict(label=zh, label_en=en, kind=kind, available=bool(enabled),
                           reason="" if enabled else reason)

    def remove(slug, name, pkg):
        allowed = apt and pkg in installed and pkg not in blocked
        reason = (f"未安装 {pkg}" if pkg not in installed else
                  f"{pkg} 属于初始镜像、受保护的包或缺少可核对的安装基线" if pkg in blocked else
                  "需要可用的 APT 与 dpkg")
        add("remove." + slug, f"{name}（只移除 {pkg}）", f"{name} (remove {pkg} only)",
            "remove-package", allowed, reason)

    for slug, (name, text) in APT.items():
        targets = text.split()
        if all(t in installed for t in targets):
            add("install." + slug, name + "（已安装，查看版本）", name + " (installed versions)", "versions")
        else:
            add("install." + slug, name + apt_zh, name + apt_en, "apt", apt,
                "需要可用的 dpkg 状态和 APT 工具")
        remove("icons" if slug == "style.icons" else slug, name, targets[0])
    add("install.package", "搜索并安装 Ubuntu 软件包" + ("" if indexed else apt_zh),
        "Find and install a package" + ("" if indexed else apt_en), "find", apt and has("fzf"),
        "需要可用的 dpkg 状态、APT 工具和 fzf")
    add("remove.package", "选择移除新增的软件包", "Remove an added package", "remove-package",
        apt and has("fzf") and bool(set(installed) - blocked), "没有可移除的新增软件包")
    for slug, (name, pkg) in DEBS.items():
        tools = apt and shell and has("curl", "dpkg-deb")
        if slug == "browser.firefox":
            tools = tools and adapter("omarchy-install-firefox") and has("gpg")
        if pkg in installed:
            add("install." + slug, name + "（已安装，查看版本）", name + " (installed version)", "versions")
        else:
            add("install." + slug, name, name, "adapter", tools)
        remove(slug, name, pkg)
    if "brave-browser" in installed:
        add("install.browser.brave", "Brave（已安装，查看版本）", "Brave (installed version)", "versions")
    remove("browser.brave", "Brave", "brave-browser")
    for slug, (name, url) in WEB.items():
        add("install." + slug, name + "（网页快捷方式）", name + " (web shortcut)", "web",
            web and not os.path.lexists(launcher(name)), "已有同名入口或网页组件不可用")
        add("remove." + slug, name + "（仅移除网页快捷方式）", name + " (remove web shortcut)",
            "remove-web", owned_web(name, url) is not None, "未找到属于该应用的完整网页快捷方式")
    add("install.webapp", "自定义网页快捷方式", "Custom web shortcut", "web", web)
    add("remove.webapp", "选择网页快捷方式", "Choose a web shortcut", "web-picker",
        has_webapps(), "没有可移除的网页快捷方式")
    missing = [n for n, url in PREINSTALL if not os.path.lexists(launcher(n))]
    add("install.preinstalls", "补充网页快捷方式 · " + "、".join(missing),
        "Add web shortcuts · " + ", ".join(missing), "web", web and missing, "快捷方式已齐全或网页组件不可用")
    add("remove.preinstalls", "选择移除预设网页快捷方式", "Choose a default web shortcut", "remove-web",
        any(owned_web(*item) for item in PREINSTALL), "没有可识别的预设快捷方式")
    add("install.ai.desktop.hermes", "Hermes Desktop（已校验归档）", "Hermes Desktop (verified archive)",
        "adapter", shell and has("curl", "tar", "zstd") and adapter("omarchy-install-hermes")
        and not os.path.lexists("/opt/hermes-desktop"), "已有 Hermes 目录或缺少工具")
    pocket = ["openssh-server", "wayvnc", "tailscale"]
    if all(p in installed for p in pocket):
        add("install.service.tailscale", "Pocket Server（已安装，查看版本）", "Pocket Server (installed versions)", "versions")
    else:
        add("install.service.tailscale", "Pocket Server · OpenSSH、WayVNC、Tailscale", "Pocket Server · OpenSSH, WayVNC, Tailscale",
            "adapter", shell and apt and has("curl", "flock"))
    remove("service.tailscale", "Tailscale", "tailscale")
    for slug, (title, tool, version, size, _, _) in CLI.items():
        state = cli_state(slug)
        label = title + " " + version
        if state == "active":
            add("install." + slug, label + "（已安装，查看路径）", label + " (installed path)", "path")
        elif state == "saved":
            add("install." + slug, label + "（离线恢复）", label + " (restore offline)", "cli")
        else:
            reason = {"missing": "需要 curl 和可用的命令目录",
                      "conflict": "命令路径、安装目录或记录不符，保留原文件",
                      "external": "已有同名命令或入口，保留原安装"}[state]
            add("install." + slug, f"{label}（{size // 1048576} MiB）", f"{label} ({size // 1048576} MiB)",
                "cli", state == "missing" and has("curl") and CLI_BIN.is_dir(), reason)
        blocked_reason = {"missing": "尚未安装", "conflict": "安装记录或入口已改变，不能安全移除",
                          "external": "同名命令不属于本安装器", "saved": "已离线保留，可从安装菜单恢复"}
        add("remove." + slug, title + "（保留本地备份）", title + " (keep offline backup)",
            "remove-cli", state == "active", title + " · " + blocked_reason.get(state, ""))
    if has("ollama"):
        add("install.ai.cli.ollama", "Ollama（已安装，查看路径）", "Ollama (installed path)", "path")
    add("install.tui", "创建终端应用快捷方式", "Create a terminal app shortcut",
        "tui", bool(tui_choices(False)), "没有可添加的终端应用，已有入口会保留")
    add("remove.tui", "移除终端应用快捷方式", "Remove a terminal app shortcut",
        "tui", bool(tui_choices(True)), "没有本项目创建且内容未被修改的终端快捷方式")
    add("install.browser.omarchy", "打开 Omarchy Browser (WebKitGTK)", "Open Omarchy Browser (WebKitGTK)",
        "open", adapter("omarchy-browser") and "gir1.2-webkit2-4.1" in installed)
    chromium = adapter("omarchy-playwright128") and os.access(
        "/opt/omarchy-chromium128/browsers/chromium-1129/chrome-linux/chrome", os.X_OK)
    add("install.browser.chromium", "检查内置 Chromium 128", "Check bundled Chromium 128", "check", chromium)
    add("install.browser.chromium-agent", "启动 Chromium 128 Agent", "Launch Chromium 128 Agent", "agent",
        chromium and adapter("omarchy-playwright-chromium"))
    for slug, engine, files in (("playwright", "Chromium 128", ("Chromium-Playwright", "Chromium-128-Agent", "Chromium")),
                                ("firefox-playwright", "Firefox", ("Firefox-Playwright",))):
        ready = chromium if slug == "playwright" else adapter("omarchy-playwright")
        add("install.browser." + slug, engine + " (Playwright) 自检并添加入口", engine + " (Playwright) test and add launcher",
            "adapter", shell and ready and adapter("omarchy-install-playwright-browser") and safe_directory()
            and not any(os.path.lexists(launcher(n)) for n in files), "已有同名入口或浏览器组件不可用")
    add("install.style.theme", "选择内置主题", "Choose a bundled theme", "theme", adapter("omarchy-image-picker"))
    add("install.style.background", "按主题下载壁纸", "Download wallpapers by theme", "background",
        adapter("omarchy-theme-backgrounds") and BACKGROUNDS.is_file())
    add("install.editor.helix", "Helix (ARM64)", "Helix (ARM64)", "helix",
        has("curl") and not any(os.path.lexists("/usr/local/bin/" + name) for name in ("hx", "helix"))
        and not has("hx"), "已有 Helix 入口或缺少下载工具")
    for slug, (name, archive) in FONTS.items():
        add("install.style.font." + slug, name + " (Nerd Font)", name + " (Nerd Font)", "font",
            shell and has("curl", "fc-cache") and not os.path.lexists("/usr/local/share/fonts/" + archive),
            "已有同名字体目录或缺少工具")
    return result


def available(english=False):
    return {k: item["label_en" if english else "label"] for k, item in catalog().items() if item["available"]}


class Cancelled(Exception):
    pass


def ask(question):
    if input(question + " [y/N] ").strip().lower() not in ("y", "yes"):
        raise Cancelled


def command(*args, capture=False, **kwargs):
    result = subprocess.run(args, check=True, text=True, env=dict(os.environ, LC_ALL="C.UTF-8"),
                            stdout=subprocess.PIPE if capture else None, **kwargs)
    return result.stdout


def choose(prompt, names):
    # The confirm dialog must only ever refer to one of the original items.
    if not names:
        raise ValueError("没有可选项目")
    if len(names) == 1:
        return names[0]
    if has("fzf"):
        env = dict(os.environ, FZF_DEFAULT_OPTS="", FZF_DEFAULT_OPTS_FILE="/dev/null")
        proc = subprocess.run(["fzf", "--no-multi", "--prompt", prompt + " > "],
                              text=True, input="\n".join(names), capture_output=True, env=env)
        choice = proc.stdout.rstrip("\n")
        if proc.returncode or choice not in names:
            raise Cancelled
        return choice
    for i, name in enumerate(names, 1):
        print(f"{i}. {name}")
    selection = input(prompt + "（输入序号，回车取消） ").strip()
    if not selection.isdigit() or not 1 <= int(selection) <= len(names):
        raise Cancelled
    return names[int(selection) - 1]


def removal_records():
    """Show previous versions separately. Only APT may resolve them, from configured sources."""
    if any(p.is_symlink() for p in (APT_RECOVERY, *APT_RECOVERY.parents)):
        return {}
    records = {}
    for file in APT_RECOVERY.glob("*.json"):
        if not PACKAGE.fullmatch(file.stem) or file.is_symlink() or not file.is_file():
            continue
        try:
            if file.stat().st_size > 2048:
                continue
            item = json.loads(file.read_text())
            if (isinstance(item, dict) and item.get("package") == file.stem
                    and isinstance(item.get("version"), str)
                    and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9+.:~-]{0,160}", item["version"])):
                records[file.stem] = item["version"]
        except (OSError, ValueError):
            continue
    return records


def install_packages(slug):
    if not any(LISTS.glob("*_Packages*")):
        ask("本机没有 APT 索引。使用当前已配置的软件源刷新索引？")
        command("apt-get", "update", "--error-on=any")
    installed, _ = packages()
    restore = ""
    if slug == "package":
        choices = sorted({n for n in command("apt-cache", "pkgnames", capture=True).splitlines()
                          if PACKAGE.fullmatch(n) and n not in installed})
        previous = removal_records()
        recover = {f"{n} · 尝试恢复 {previous[n]}": n for n in choices if n in previous}
        selected = choose("搜索要安装的软件包", list(recover) + choices)
        if selected in recover:
            name = recover[selected]
            names = [name]
            restore = name + "=" + previous[name]
            print("仅当当前软件源仍提供该版本时才能恢复。普通条目可安装当前候选版本。")
        else:
            names = [selected]
    else:
        names = [name for name in APT[slug][1].split() if name not in installed]
    if not names:
        raise ValueError("这些软件包已经安装")
    requested = [restore] if restore else names
    args = ("--no-remove", "--no-install-recommends", "install", *requested)
    plan = command("apt-get", "-s", *args, capture=True)
    print(plan)
    changes = set(re.findall(r"^Inst ([^ :]+)", plan, re.M))
    if not set(names) <= changes or re.search(r"^(Remv|Purg) ", plan, re.M):
        raise ValueError("安装计划与所选软件包不符，已停止")
    if changes & set(installed):
        raise ValueError("需要先升级现有软件包，请在维护页完成系统更新后重试")
    ask("按上面列出的依赖计划安装 " + " ".join(requested) + "？")
    command("apt-get", *args)


def remove_package(slug):
    installed, blocked = packages()
    if slug == "package":
        name = choose("移除哪个新增软件包", sorted(set(installed) - blocked))
    elif slug == "service.tailscale":
        name = "tailscale"
    elif slug == "icons":
        name = APT["style.icons"][1]
    elif slug == "browser.brave":
        name = "brave-browser"
    elif slug in DEBS:
        name = DEBS[slug][1]
    else:
        name = APT[slug][1].split()[0]
    if name not in installed or name in blocked or not PACKAGE.fullmatch(name):
        raise ValueError("所选软件包不在可移除列表")
    plan = command("apt-get", "-s", "--no-auto-remove", "remove", name, capture=True)
    print(plan)
    actions = re.findall(r"^(Remv|Purg|Inst|Conf) ([^ :]+)", plan, re.M)
    if actions != [("Remv", name)]:
        raise ValueError("卸载会影响其他软件包，已停止")
    ask(f"仅移除 {name} {installed[name]} 并保留配置文件？")
    latest, protected = packages()
    if latest.get(name) != installed[name] or name in protected:
        raise ValueError("软件包状态已改变，请重新选择")
    # dpkg cannot expand a name to a regex or remove a reverse dependency.
    if any(p.is_symlink() for p in (APT_RECOVERY, *APT_RECOVERY.parents)):
        raise ValueError("卸载记录目录不可安全写入")
    APT_RECOVERY.mkdir(parents=True, exist_ok=True)
    receipt = APT_RECOVERY / (name + ".json")
    if os.path.lexists(receipt) and name not in removal_records():
        raise ValueError("保留已有的非受管记录，取消卸载")
    with tempfile.TemporaryDirectory(dir=APT_RECOVERY) as tmp:
        staged = Path(tmp) / "record"
        staged.write_text(json.dumps({"package": name, "version": installed[name]}))
        command("dpkg", "--remove", name)
        staged.replace(receipt)
    print("已保存软件包名和版本。可在软件包搜索中尝试恢复原版本，取决于当前软件源。")


def validate_web(name, url):
    if (not name or name.startswith(".") or not name.isprintable() or len(name) > 100
            or "/" in name or "\\" in name or name != name.strip()):
        raise ValueError("请使用不含路径或控制字符的应用名称")
    parsed = urlsplit(url)
    if (parsed.scheme not in ("https", "http") or not parsed.hostname or parsed.username is not None
            or len(url) > 4096 or not url.isprintable() or any(c.isspace() for c in url)):
        raise ValueError("请提供不含凭据和空白字符的完整 HTTP(S) 网址")


def install_web(slug):
    if slug == "webapp":
        name = input("网页快捷方式名称（回车取消） ").strip()
        if not name:
            raise Cancelled
        url = input("完整 HTTP(S) 网址（回车取消） ").strip()
        if not url:
            raise Cancelled
        items = [(name, url)]
    elif slug == "preinstalls":
        items = [(n, u) for n, u in PREINSTALL if not os.path.lexists(launcher(n))]
    else:
        items = [WEB[slug]]
    for name, url in items:
        validate_web(name, url)
        if not safe_directory() or os.path.lexists(launcher(name)):
            raise ValueError("已有同名入口或应用目录不安全，已保留原文件")
        print(f"{name} → {url}")
    if not items:
        raise ValueError("快捷方式已齐全")
    ask("创建以上网页快捷方式？")
    for name, url in items:
        if not safe_directory() or os.path.lexists(launcher(name)):
            raise ValueError("文件已变化，已停止")
        command(BIN / "omarchy-installer.sh", "--adapter", "install.webapp", name, url, input="y\n")


def remove_web(slug):
    targets = PREINSTALL if slug == "preinstalls" else (WEB[slug],)
    choices = {n: u for n, u in targets if owned_web(n, u)}
    name = choose("移除哪个预设快捷方式", list(choices))
    url = choices[name]
    data = owned_web(name, url)
    if data is None:
        raise ValueError("原快捷方式已变化")
    ask(f"仅移除 {name}.desktop（{url}）？")
    if owned_web(name, url) != data:
        raise ValueError("快捷方式已变化，已保留")
    launcher(name).unlink()


def backgrounds():
    themes = json.loads(BACKGROUNDS.read_text())["themes"]
    theme = choose("下载哪个主题的壁纸", sorted(k for k, v in themes.items() if v and re.fullmatch("[a-z0-9-]+", k)))
    ask(f"下载并校验 {theme} 的 {len(themes[theme])} 张壁纸？")
    command(BIN / "omarchy-theme-backgrounds", "ensure", theme)


def verified_asset(repo, filename, dest):
    """Use a specific GitHub release asset and its advertised SHA-256, or stop."""
    curl = ("curl", "--proto", "=https", "--proto-redir", "=https", "-fsSL")
    release = json.loads(command(*curl, f"https://api.github.com/repos/{repo}/releases/latest", capture=True))
    tag = release["tag_name"]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", tag):
        raise ValueError("版本号无效")
    asset = filename.format(tag=tag)
    matches = [r for r in release["assets"] if r["name"] == asset]
    if len(matches) != 1 or not re.fullmatch("sha256:[0-9a-f]{64}", matches[0].get("digest") or ""):
        raise ValueError("发布页缺少对应资源或可核对的 SHA-256")
    command(*curl, "-o", dest, f"https://github.com/{repo}/releases/download/{tag}/{asset}")
    digest = hashlib.sha256()
    with dest.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            digest.update(chunk)
    if matches[0]["digest"] != "sha256:" + digest.hexdigest():
        raise ValueError("发布资源 SHA-256 不匹配")
    return tag


def install_archive(slug):
    helix = slug == "editor.helix"
    parent = Path("/opt" if helix else "/usr/local/share/fonts")
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        archive = Path(tmp) / "archive"
        staged = Path(tmp) / "files"
        staged.mkdir()
        if helix:
            tag = verified_asset("helix-editor/helix", "helix-{tag}-aarch64-linux.tar.xz", archive)
            name = f"helix-{tag}-aarch64-linux"
            with tarfile.open(archive, "r:xz") as app:
                for item in app:
                    if item.isdir() and item.name == name:
                        continue
                    if not (item.isdir() or item.isfile()) or not item.name.startswith(name + "/"):
                        raise ValueError("Helix 归档包含非预期路径")
                    app.extract(item, staged, filter="data")
            staged = staged / name
            if not os.access(staged / "hx", os.X_OK):
                raise ValueError("Helix 缺少可执行文件")
        else:
            name = FONTS[slug.rsplit(".", 1)[1]][1]
            repo = "subframe7536/maple-font" if name == "MapleMono-NF-CN" else "ryanoasis/nerd-fonts"
            verified_asset(repo, name + ".zip", archive)
            with zipfile.ZipFile(archive) as fonts:
                for member in fonts.infolist():
                    basename = Path(member.filename).name
                    if basename.lower().endswith((".ttf", ".otf")):
                        with fonts.open(member) as src, (staged / basename).open("xb") as out:
                            shutil.copyfileobj(src, out)
            if not any(staged.iterdir()):
                raise ValueError("归档缺少字体文件")
        target = parent / name
        if os.path.lexists(target):
            raise ValueError("已保留同名目录")
        staged.rename(target)
    if helix:
        for binary in ("hx", "helix"):
            (Path("/usr/local/bin") / binary).symlink_to(target / "hx")
    else:
        command("fc-cache", "-f", target)
    print("已安装", target)


def run(key):
    key = canonical(key)
    catalog.cache_clear()
    item = catalog().get(key)
    if not item or not item["available"]:
        raise ValueError(item["reason"] if item else "未知的软件操作")
    slug = key.split(".", 1)[1]
    kind = item["kind"]
    if kind == "versions":
        if slug in APT:
            names = APT[slug][1].split()
        elif slug in DEBS:
            names = [DEBS[slug][1]]
        elif slug == "browser.brave":
            names = ["brave-browser"]
        else:
            names = ["openssh-server", "wayvnc", "tailscale"]
        installed, _ = packages()
        for name in names:
            print(name, installed[name])
    elif kind == "path":
        print(CLI_BIN / CLI[slug][1] if slug in CLI else shutil.which("ollama"))
    elif kind in ("cli", "remove-cli"):
        change_cli(slug, kind == "remove-cli")
    elif kind == "tui":
        change_tui(key.startswith("remove."))
    elif kind in ("apt", "find"):
        install_packages(slug)
    elif kind == "remove-package":
        remove_package(slug)
    elif kind == "web":
        install_web(slug)
    elif kind == "remove-web":
        remove_web(slug)
    elif kind == "web-picker":
        command(BIN / "omarchy-menu-ui", "remove.webapp")
    elif kind == "theme":
        command(BIN / "omarchy-menu-ui", "appearance.theme")
    elif kind == "background":
        backgrounds()
    elif kind == "open":
        command(BIN / "omarchy-browser")
    elif kind == "check":
        command(BIN / "omarchy-playwright128", "check")
    elif kind == "agent":
        command(BIN / "omarchy-playwright-chromium", "--agent")
    elif kind in ("adapter", "font", "helix"):
        ask("使用项目安装器下载并安装 " + item["label"] + "？")
        catalog.cache_clear()
        if not catalog()[key]["available"]:
            raise ValueError("安装条件已改变，请重新选择")
        if kind == "adapter":
            command(BIN / "omarchy-installer.sh", "--adapter", key, input="y\n")
        else:
            install_archive(slug)
    else:
        raise ValueError("不支持此操作")
    catalog.cache_clear()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["list", "catalog", "run"])
    parser.add_argument("key", nargs="?")
    args = parser.parse_args()
    if args.action != "run":
        print(json.dumps(catalog() if args.action == "catalog" else available(), ensure_ascii=False, indent=2))
        return 0
    if not args.key:
        parser.error("run requires one menu ID")
    try:
        run(args.key)
    except (Cancelled, KeyboardInterrupt, EOFError):
        print("已取消")
        return 130
    except (OSError, ValueError, KeyError, tarfile.TarError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
        print(f"操作未完成 · {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
