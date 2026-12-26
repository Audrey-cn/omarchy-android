#!/usr/bin/env python3
"""Menu actions owned by the Ubuntu guest, Waybar and the current Android session."""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile

ROOT = Path.home()
RESOLVER = Path("/etc/resolv.conf")
MIRROR = ROOT / ".config/omarchy/download-mirror.json"
QUEUE = Path("/tmp/omarchy-browser-queue")
HERDR = ROOT / ".local/share/omarchy/bin/omarchy-menu-herdr-keybindings"
# These are selectable presets, never applied at installation or startup.
DNS = {"cloudflare": ("1.1.1.1", "1.0.0.1"), "google": ("8.8.8.8", "8.8.4.4"),
       "alidns": ("223.5.5.5", "223.6.6.6")}
STAMP = b"# Omarchy Ubuntu DNS v1 "
SAVED = b"# omarchy-saved: "
HOST = {
    "system.logout": ("logout", "关闭 Ubuntu 桌面", "Stop Ubuntu desktop"),
    "system.suspend": ("background", "将桌面切到后台", "Send desktop to background"),
    "setup.security.fingerprint": ("security", "Android 安全与生物识别", "Android security & biometrics"),
    "setup.network.qr": ("wifi", "在 Android 中分享 Wi-Fi", "Share Wi-Fi in Android"),
    "update.hardware.wifi": ("wifi", "Android Wi-Fi 设置", "Android Wi-Fi settings"),
    "update.hardware.bluetooth": ("bluetooth", "Android 蓝牙设置", "Android Bluetooth settings"),
    "update.time": ("time", "Android 日期和时间", "Android date & time"),
}
WIDGETS = {
    "utc": ("世界时钟 · UTC", "World clock · UTC", "clock", {"timezone":"UTC", "format":" UTC {:%H:%M} "}),
    "date": ("短日期", "Short date", "clock", {"format":" {:%m/%d} "}),
    "seconds": ("秒钟", "Seconds", "clock", {"format":" {:%S} s ", "interval":1}),
    "disk": ("剩余空间", "Free space", "disk", {"path":"/", "format":" 󰋊 {free} ", "interval":60}),
    "ram": ("内存占用", "Memory usage", "memory", {"format":" 󰍛 {percentage}% ", "interval":10}),
}


def regular(path, limit=65536):
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError("Linked configuration left unchanged")
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_nlink != 1 or path.stat().st_size > limit:
        raise ValueError("Custom configuration left unchanged")
    return path.read_bytes()


def replace(path, before, data):
    if regular(path) != before:
        raise ValueError("Configuration changed. Reopen the menu.")
    if before == data:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fp:
        temp = Path(fp.name)
    try:
        with temp.open("wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        if regular(path) != before:
            raise ValueError("Configuration changed. Reopen the menu.")
        if before is not None:
            temp.chmod(path.stat().st_mode & 0o777)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def addresses(text):
    items = text.replace(",", " ").split()
    if not 1 <= len(items) <= 3 or "%" in text:
        raise ValueError("Enter 1–3 DNS server IP addresses")
    values = [ipaddress.ip_address(s) for s in items]
    if any(ip.is_multicast or ip.is_unspecified for ip in values):
        raise ValueError("Invalid DNS server")
    return tuple(map(str, values))


def dns_bytes(original, mode, servers=()):
    if mode == "dhcp":
        return original
    if mode == "custom":
        servers = addresses(" ".join(servers))
    elif mode in DNS:
        servers = DNS[mode]
    else:
        raise ValueError("Unknown DNS preset")
    body = b"".join(b"nameserver " + ip.encode() + b"\n" for ip in servers)
    body += re.sub(rb"(?m)^(?=[ \t]*nameserver[ \t])", SAVED, original)
    return STAMP + mode.encode() + b" " + str(len(servers)).encode() + b" " + hashlib.sha256(body).hexdigest().encode() + b"\n" + body


def resolver(data):
    """Restore exact bytes. A hand edit, symlink or an externally managed file disables writing."""
    if not data or b"\x00" in data or any(s in data.lower() for s in (b"do not edit", b"systemd-resolved", b"networkmanager")):
        raise ValueError("Externally managed DNS")
    if data.startswith(STAMP):
        header, _, body = data[len(STAMP):].partition(b"\n")
        fields = header.split()
        if len(fields) != 3 or fields[1] not in (b"1", b"2", b"3") or hashlib.sha256(body).hexdigest().encode() != fields[2]:
            raise ValueError("DNS changed since last selection")
        lines = body.split(b"\n", int(fields[1]))
        servers = tuple(line.removeprefix(b"nameserver ").decode() for line in lines[:-1])
        original = re.sub(b"(?m)^" + re.escape(SAVED), b"", lines[-1])
        mode = fields[0].decode()
        if mode == "dhcp" or dns_bytes(original, mode, servers) != data:
            raise ValueError("Unrecognized DNS configuration")
        return mode, original
    if SAVED in data or STAMP in data or not re.search(rb"(?m)^[ \t]*nameserver[ \t]+", data):
        raise ValueError("Unsupported DNS configuration")
    return "dhcp", data


def host_session():
    path = os.environ.get("OMARCHY_ANDROID_UPDATES", "")
    if os.environ.get("OMARCHY_RUNTIME_KIND") == "proot-app" and re.fullmatch(r"/tmp/system-[a-zA-Z0-9_-]+", path):
        if not Path(path).is_symlink() and (Path(path) / "menu-v1").is_file():
            return Path(path).name


def host_request(target):
    session = host_session()
    if not session or target not in {v[0] for v in HOST.values()}:
        raise ValueError("Requires the Android desktop menu bridge")
    QUEUE.mkdir(mode=0o700, exist_ok=True)
    if QUEUE.is_symlink():
        raise ValueError("Invalid menu queue")
    with tempfile.NamedTemporaryFile(dir=QUEUE, delete=False) as fp:
        path = Path(fp.name)
        fp.write(json.dumps({"action":"desktop_menu", "target":target, "session":session}).encode())
    try:
        path.rename(path.with_suffix(".json"))
    finally:
        path.unlink(missing_ok=True)


def widgets(prefs):
    items = prefs.get("waybar-widgets", [])
    if (not isinstance(items, list) or len(items) > 12 or
        any(not isinstance(w, list) or len(w) != 3 or not isinstance(w[0], str) or
            w[0] not in WIDGETS or w[1] not in ("left","right") or not isinstance(w[2], bool) for w in items)):
        raise ValueError("Invalid Waybar widgets")
    return items


def extend_waybar(modules, vertical):
    prefs = runpy.run_path(str(Path(__file__).resolve().with_name("omarchy-menu-actions.py")))["preferences"]()
    for i, (kind, side, enabled) in enumerate(widgets(prefs)):
        if not enabled:
            continue
        module, config = WIDGETS[kind][2:]
        key = f"{module}#omarchy{i}"
        modules[key] = dict(config)
        if vertical:
            modules[key]["rotate"] = 90
        modules["modules-" + side].append(key)


def plugin(menu, action):
    pick, tr, provider = menu["wofi_pick"], menu["tr"], menu["actions"]()
    if menu["theme_engine"]()["waybar_profile"]()[2] is None:
        raise ValueError(tr("保留自定义顶栏，未应用组件", "Custom bar preserved"))
    old = widgets(provider["preferences"](strict=True))
    items = list(old)
    sides = {"left":tr("左侧 / 上方", "Left / top"), "right":tr("右侧 / 下方", "Right / bottom")}
    def select(title, choices):
        if not choices:
            raise ValueError(tr("当前没有符合条件的组件", "No matching widgets"))
        return choices.get(pick(title, list(choices), 390, min(455, 96 + 40*len(choices))))
    if action == "add":
        kind = select(tr("添加顶栏组件", "Add bar widget"), {tr(*v[:2]):k for k,v in WIDGETS.items()})
        if not kind:
            return
    else:
        choices = {f"{i+1}  {tr(*WIDGETS[k][:2])} · {sides[s]}":i for i,(k,s,on) in enumerate(items)
                   if action not in ("enable","disable") or on == (action == "disable")}
        index = select(tr("选择组件", "Choose widget"), choices)
        if index is None:
            return
        kind, side, enabled = items[index]
    if action in ("add","clone"):
        side = select(tr("放置位置", "Placement"), {v:k for k,v in sides.items()})
        if not side:
            return
        items.append([kind,side,True])
    elif action == "remove":
        ok = tr("移除", "Remove") + " " + tr(*WIDGETS[kind][:2])
        if pick(tr("仅移除此组件", "Remove this widget only"), [tr("取消","Cancel"),ok], 370,185) != ok:
            return
        items.pop(index)
    else:
        items[index] = [kind,side,action == "enable"]
    if len(items)>12 or sum(w[2] for w in items)>3:
        raise ValueError(tr("最多启用 3 个组件，先停用一个", "Disable a widget first (3 active maximum)"))
    if old != widgets(provider["preferences"](strict=True)):
        raise ValueError(tr("组件已更改，请重新选择", "Widgets changed. Try again."))
    provider["save"]("waybar-widgets", items or None)
    if menu["session_running"]("waybar"):
        subprocess.Popen(["/usr/local/bin/launch-waybar"], env=menu["wl_env"]())


def mirror_config(data):
    if data is None:
        return {"mode":"direct"}
    value = json.loads(data)
    if not isinstance(value,dict) or value.get("mode") not in ("direct","accel","custom"):
        raise ValueError("Custom routes left unchanged")
    return value


def capabilities(menu):
    tr = menu["tr"]
    labels = {
        "setup.network": tr("网络", "Network"),
        "setup.network.status": tr("网络状态", "Network status"),
        "setup.region.edition": tr("下载线路", "Download routes"),
        "setup.region.edition.settings": tr("软件源与自定义线路", "APT & custom routes"),
    }
    checked = set()
    if host_session():
        labels.update({k:tr(*v[1:]) for k,v in HOST.items()})
    if "OMARCHY_GITHUB_MIRROR" not in os.environ:
        try:
            mode = mirror_config(regular(MIRROR))["mode"]
            labels["setup.region.edition.global"] = tr("全球 · 直连 GitHub", "Global · direct GitHub")
            labels["setup.region.edition.cn"] = tr("中国 · 发行包加速", "China · release mirrors")
            if mode != "custom":
                checked.add("setup.region.edition." + ("cn" if mode == "accel" else "global"))
        except (ValueError,OSError):
            pass
    if os.environ.get("OMARCHY_RUNTIME_KIND") == "proot-app":
        try:
            mode, _ = resolver(regular(RESOLVER, 32768))
            checked.add("setup.network.dns." + mode)
            labels.update({"setup.network.dns": tr("Ubuntu 域名解析", "Ubuntu DNS"),
                           "setup.network.dns.dhcp": tr("恢复原始 DNS", "Original DNS"),
                           "setup.network.dns.custom":tr("自定义 IP 地址", "Custom IP addresses")})
            for name in DNS:
                labels["setup.network.dns."+name] = ""
        except (ValueError, OSError):
            pass
        if shutil.which("pactl") and Path("/tmp/pulse/native").is_socket():
            labels["update.hardware.audio"] = tr("修复 Ubuntu 音频输出", "Repair Ubuntu audio output")
    if shutil.which("ssh-agent") and shutil.which("bash"):
        labels["setup.security.ssh-agent"] = tr("临时 SSH Agent 终端", "Temporary SSH agent shell")
    if shutil.which("git"):
        for kind, name in (("themes",tr("主题","themes")), ("icons",tr("图标","icons")), ("games",tr("游戏","games"))):
            try:
                if repositories(kind):
                    labels["update."+kind] = tr("更新独立 Git "+name, "Update Git "+name)
            except OSError:
                continue
    if shutil.which("herdr") and HERDR.is_file() and not HERDR.is_symlink():
        labels["learn.herdr-keybindings"] = ""
    try:
        items = widgets(menu["actions"]()["preferences"]())
        if menu["theme_engine"]().get("waybar_profile", lambda:(None, None, None))()[2] is not None:
            labels["setup.plugin"] = tr("顶栏组件", "Waybar widgets")
            labels["setup.plugin.add"] = tr("添加组件", "Add widget")
            if items:
                labels["setup.plugin.remove"] = tr("移除组件", "Remove widget")
                labels["setup.plugin.clone"] = tr("复制到另一位置", "Duplicate widget")
            if any(not e for _,_,e in items):
                labels["setup.plugin.enable"] = tr("启用组件", "Enable widget")
            if any(e for _,_,e in items):
                labels["setup.plugin.disable"] = tr("停用组件", "Disable widget")
    except (ValueError, KeyError, OSError, subprocess.SubprocessError):
        pass
    return labels, checked


def execute(key, menu):
    tr, pick = menu["tr"], menu["wofi_pick"]
    value = key.rsplit(".",1)[-1]
    def approve(text):
        return pick(tr("确认操作","Confirm"), [tr("取消","Cancel"), text], 530, 188) == text
    if key in HOST:
        host_request(HOST[key][0])
    elif key in ("setup.network.status","setup.region.edition.settings"):
        panel = "network" if value == "status" else "update"
        subprocess.Popen(["/usr/local/bin/omarchy-panel",panel], env={**menu["wl_env"](),"GDK_BACKEND":"wayland"})
    elif key.startswith("setup.network.dns."):
        before = regular(RESOLVER,32768)
        _, original = resolver(before)
        servers = ()
        if value == "custom":
            answer = pick(tr("输入 1–3 个 IP，以空格分隔", "Enter 1–3 IPs separated by spaces"), ["1.1.1.1", "8.8.8.8", "223.5.5.5"], 475,235)
            if not answer:
                return
            servers = addresses(answer)
        data = dns_bytes(original, value, servers)
        title = "Ubuntu DNS · " + (", ".join(DNS.get(value,servers)) or tr("恢复原始配置","Restore original"))
        if approve(title):
            replace(RESOLVER, before, data)
    elif key in ("setup.region.edition.global","setup.region.edition.cn"):
        before = regular(MIRROR)
        config = mirror_config(before)
        mode = "direct" if value == "global" else "accel"
        text = tr("仅 GitHub 发行包 · 使用第三方镜像", "GitHub releases only · third-party mirrors") if value == "cn" else tr("仅 GitHub 发行包 · 直连", "GitHub releases only · direct")
        if approve(text) and config["mode"] != mode:
            config["mode"] = mode
            replace(MIRROR, before, json.dumps(config, ensure_ascii=False).encode())
    elif key.startswith("setup.plugin."):
        plugin(menu,value)
    elif key == "update.hardware.audio":
        if not approve(tr("重新选择 Ubuntu 音频输出", "Reconnect Ubuntu output")):
            return
        env = {**menu["wl_env"](), "PULSE_SERVER":"unix:/tmp/pulse/native"}
        def pulse(*args):
            return subprocess.check_output(["pactl",*args],env=env,text=True,timeout=4).strip()
        if not any(row.split()[1:2] == ["omarchy_out"] for row in pulse("list","short","sinks").splitlines()):
            raise ValueError(tr("未找到 Android 音频输出", "Android audio output unavailable"))
        pulse("set-default-sink","omarchy_out")
        if pulse("get-default-sink") != "omarchy_out":
            raise ValueError(tr("未能切换音频输出","Could not select output"))
    elif key == "setup.security.ssh-agent":
        if approve(tr("仅本终端有效 · 退出即关闭", "Only in this terminal · stop on exit")):
            menu["run_in_terminal"]("SSH Agent", "ssh-agent -t 3600 /bin/bash --noprofile --norc -i")
    elif key in ("update.themes", "update.icons", "update.games"):
        paths = repositories(value)
        name = pick(tr("选择独立仓库", "Select a standalone clone"), list(paths), 440,340)
        if name in paths and approve(tr("仅快进更新 · ","Fast-forward only · ")+name):
            if paths[name] != repositories(value).get(name):
                raise ValueError("Folder changed")
            update_clone(paths[name])
            pick(tr("已更新", "Updated"),[name],390,165)
    elif key == "learn.herdr-keybindings":
        # Never interpret a shell fragment from the image menu or a local shortcut.
        rows = subprocess.check_output([str(HERDR),"--print"], text=True, timeout=6, env=menu["wl_env"]()).splitlines()
        pick("Herdr",rows or [tr("没有可用快捷键", "No shortcuts")],570,445)
    else:
        raise ValueError("Unknown guest action")


def repositories(kind):
    """Only first-level, standalone user clones. Never update the bundled image or worktrees."""
    folder = ROOT / {"games":"Games/vibes", "icons":".config/omarchy/icons", "themes":".config/omarchy/themes"}[kind]
    if any(p.is_symlink() for p in (folder,*folder.parents)) or not folder.is_dir():
        return {}
    return {p.name:p for p in sorted(folder.iterdir())
            if not p.is_symlink() and (p/".git").is_dir() and not (p/".git").is_symlink()
            and not p.name.startswith((".","-")) and p.name.isprintable() and p.name.strip()==p.name}


def update_clone(folder):
    """Fetch only the tracked upstream. Reject local changes, links, submodules or divergence."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_ALLOW_PROTOCOL="https", GIT_CONFIG_NOSYSTEM="1")
    def git(*args):
        return subprocess.check_output(["git","-C",str(folder),"-c","core.hooksPath=/dev/null",
                "-c","core.fsmonitor=false","-c","credential.helper=",
                *args],env=env,timeout=90,stderr=subprocess.DEVNULL)
    if git("status","--porcelain","--ignored","--untracked-files=all"):
        raise ValueError("Local files left unchanged")
    tracking = git("rev-parse","--abbrev-ref","--symbolic-full-name","@{upstream}").decode().strip()
    if not tracking.startswith("origin/") or not git("remote","get-url","origin").startswith(b"https://"):
        raise ValueError("Requires an HTTPS origin with a tracked branch")
    git("fetch","--no-tags","--no-recurse-submodules","origin")
    target = git("rev-parse","--verify","@{upstream}^{commit}").decode().strip()
    git("merge-base","--is-ancestor","HEAD",target)
    if any(row.startswith((b"120000 ",b"160000 ")) for row in git("ls-tree","-r","-z",target).split(b"\0")):
        raise ValueError("Upstream contains links or submodules")
    if git("status","--porcelain","--ignored","--untracked-files=all"):
        raise ValueError("Local changes left unchanged")
    git("merge","--ff-only",target)


def publish_new(staged, target):
    """Publish a new file in the staging filesystem, without PRoot hard links.

    With --link2symlink a hard link would depend on a hidden file in the
    temporary directory. Reserve the unused name exclusively and atomically
    replace our own empty file. Never truncate a pre-existing destination.
    """
    with staged.open("rb") as source:
        os.fsync(source.fileno())
    fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        owner = os.fstat(fd)

        def reserved():
            try:
                current = target.lstat()
                return (os.path.samestat(current, owner) and current.st_size == 0
                        and current.st_nlink == 1 and current.st_mtime_ns == owner.st_mtime_ns)
            except OSError:
                return False

        if not reserved():
            raise ValueError("Destination changed")
        try:
            staged.replace(target)
        except OSError:
            if reserved():
                target.unlink()
            raise
    finally:
        os.close(fd)
