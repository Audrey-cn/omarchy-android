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
BACKGROUNDS = Path("/usr/lib/omarchy-android/desktop/defaults/theme-backgrounds.json")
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
    return not any(p.is_symlink() for p in (APPS, *APPS.parents)) and (not APPS.exists() or APPS.is_dir())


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


@functools.lru_cache(maxsize=1)
def catalog():
    """One read-only snapshot per menu process. No network, APT or user actions."""
    result = {}
    for prefix, extra in (("install.", INSTALL_ONLY), ("remove.", REMOVE_ONLY)):
        for slug in BOTH + extra:
            reason = "此平台没有已核实的安装方式" if prefix == "install." else "没有可安全识别的卸载目标"
            result[prefix + slug] = dict(label=slug, label_en=slug, available=False, reason=reason, kind="unsupported")
    if not noble():
        for item in result.values():
            item["reason"] = "仅适用于 Ubuntu 24.04 ARM64 容器"
        return result
    installed, blocked = packages()
    apt = bool(installed) and has("apt-get", "apt-cache", "dpkg")
    shell = adapter("omarchy-installer.sh")
    web = shell and safe_directory() and adapter("omarchy-launch-webapp") and adapter("omarchy-browser")

    def add(key, zh, en, kind, enabled=True, reason="缺少运行依赖"):
        if key not in result:
            return
        result[key] = dict(label=zh, label_en=en, kind=kind, available=bool(enabled),
                           reason="" if enabled else reason)

    def remove(slug, name, pkg):
        allowed = apt and pkg in installed and pkg not in blocked
        add("remove." + slug, f"{name}（只移除 {pkg}）", f"{name} (remove {pkg} only)",
            "remove-package", allowed, "镜像自带、受保护或尚未安装")

    for slug, (name, text) in APT.items():
        targets = text.split()
        if all(t in installed for t in targets):
            add("install." + slug, name + "（已安装，查看版本）", name + " (installed versions)", "versions")
        else:
            add("install." + slug, name + "（Ubuntu 软件包）", name + " (Ubuntu packages)", "apt", apt)
        remove(slug, name, targets[0])
    add("install.package", "搜索并安装 Ubuntu 软件包", "Find and install a package", "find", apt and has("fzf"))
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
    for cli in ("claude", "codex", "opencode", "ollama"):
        if has(cli):
            add("install.ai.cli." + cli, cli + "（已安装，查看路径）", cli + " (installed path)", "path")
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


def install_packages(slug):
    if not any(LISTS.glob("*_Packages*")):
        ask("本机没有 APT 索引。使用当前已配置的软件源刷新索引？")
        command("apt-get", "update", "--error-on=any")
    installed, _ = packages()
    if slug == "package":
        choices = sorted({n for n in command("apt-cache", "pkgnames", capture=True).splitlines()
                          if PACKAGE.fullmatch(n) and n not in installed})
        names = [choose("搜索要安装的软件包", choices)]
    else:
        names = [name for name in APT[slug][1].split() if name not in installed]
    if not names:
        raise ValueError("这些软件包已经安装")
    args = ("--no-remove", "--no-install-recommends", "install", *names)
    plan = command("apt-get", "-s", *args, capture=True)
    print(plan)
    changes = set(re.findall(r"^Inst ([^ :]+)", plan, re.M))
    if not set(names) <= changes or re.search(r"^(Remv|Purg) ", plan, re.M):
        raise ValueError("安装计划与所选软件包不符，已停止")
    if changes & set(installed):
        raise ValueError("需要先升级现有软件包，请在维护页完成系统更新后重试")
    ask("按上面列出的依赖计划安装 " + " ".join(names) + "？")
    command("apt-get", *args)


def remove_package(slug):
    installed, blocked = packages()
    if slug == "package":
        name = choose("移除哪个新增软件包", sorted(set(installed) - blocked))
    elif slug == "service.tailscale":
        name = "tailscale"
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
    command("dpkg", "--remove", name)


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
            verified_asset("ryanoasis/nerd-fonts", name + ".zip", archive)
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
        else:
            names = ["openssh-server", "wayvnc", "tailscale"]
        installed, _ = packages()
        for name in names:
            print(name, installed[name])
    elif kind == "path":
        print(shutil.which(slug.split(".")[-1]))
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
