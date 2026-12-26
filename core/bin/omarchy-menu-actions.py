#!/usr/bin/env python3
"""Ubuntu/Sway actions. Separate runtime overrides from user-owned Sway and XDG files."""
import fcntl
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

HOME = Path.home()
CONFIG = HOME / ".config/omarchy/desktop-region.json"
INDICATORS = HOME / ".local/state/omarchy/indicators"
ICONS = Path("/usr/share/icons")
ZONE = Path("/usr/share/zoneinfo")
APPS = {
    "browser": {"omarchy": "omarchy-browser", "chromium": "omarchy-chromium", "firefox": "firefox",
                "brave": "brave-browser", "chrome": "google-chrome", "edge": "microsoft-edge", "zen": "zen"},
    "terminal": {"alacritty": "alacritty", "foot": "foot", "kitty": "kitty", "ghostty": "ghostty"},
    "editor": {"neovim": "nvim", "vim": "vim", "vscode": "code", "cursor": "cursor",
               "zed": "zed", "sublime": "sublime_text", "helix": "hx", "emacs": "emacs"},
}
TOGGLES = {"notifications": "dnd", "nightlight": "night", "idle-lock": "awake"}
DOCS = {"learn.omarchy": "https://learn.omacom.io/2/the-omarchy-manual",
        "learn.hyprland": "https://wiki.hypr.land/", "learn.community": "https://discord.gg/tXFUdasqhY"}
PANELS = {"setup.network": "network", "setup.input": "keyboard", "setup.keyboard.inputs": "keyboard",
          "setup.monitor": "monitor", "setup.bluetooth": "bluetooth", "setup.region.edition": "update"}


def unique(pairs):
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError("Duplicate preferences")
    return result


def preferences(strict=False):
    try:
        if any(p.is_symlink() for p in (CONFIG, *CONFIG.parents)):
            raise ValueError("Linked preferences left unchanged")
        if not CONFIG.exists():
            return {}
        if not CONFIG.is_file() or CONFIG.stat().st_nlink != 1:
            raise ValueError("Custom preferences left unchanged")
        values = json.loads(CONFIG.read_text(), object_pairs_hook=unique)
        if not isinstance(values, dict):
            raise ValueError("Invalid preferences")
        return values
    except (OSError, ValueError):
        if strict:
            raise
        return {}


def save(name, value):
    values = preferences(strict=True)
    old = values.copy()
    if value is None:
        values.pop(name, None)
    else:
        values[name] = value
    if values == old:
        return
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CONFIG.parent) as directory:
        staged = Path(directory) / "settings"
        staged.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n")
        if preferences(strict=True) != old:
            raise ValueError("Settings changed, please try again")
        staged.replace(CONFIG)


def default_command(kind):
    choices = list(APPS[kind].values())
    saved = preferences().get(kind)
    return saved if saved in choices and shutil.which(saved) else next((c for c in choices if shutil.which(c)), choices[0])


def icons():
    return sorted(p.name for p in ICONS.iterdir() if (p / "index.theme").is_file()
                  and p.name not in {"default", "hicolor", "LoginIcons"} and p.name.isprintable())


def zones():
    result = ["UTC"]
    for line in (ZONE / "zone.tab").read_text().splitlines():
        if line and not line.startswith("#"):
            name = line.split("\t")[2]
            if (ZONE / name).is_file():
                result.append(name)
    return sorted(set(result))


def routes(english=False):
    def label(zh, en):
        return en if english else zh
    result = dict.fromkeys([*DOCS, *PANELS, "appearance.icons", "setup.region.formats", "setup.git",
                            "setup.config.xcompose", "setup.keyboard.keybindings", "system.screensaver",
                            "appearance.windows.gaps-on", "appearance.windows.gaps-off",
                            "appearance.windows.one-window-ratio-on", "appearance.windows.one-window-ratio-off",
                            "appearance.windows.transparency.transparent", "appearance.windows.transparency.opaque",
                            "update.config.dock"], "")
    result.update({
        "setup.config.hyprland": label("Sway 配置", "Sway config"),
        "setup.keyboard.keybindings": label("快捷键配置", "Edit bindings"),
        "setup.network": label("网络状态", "Network status"),
        "setup.monitor": label("显示", "Display"),
        "setup.bluetooth": label("蓝牙", "Bluetooth"),
        "setup.region.edition": label("下载线路", "Download mirrors"),
        "setup.default.browser.omarchy": "Omarchy (WebKitGTK)",
        "update.process.shell": label("重启顶栏和 Dock", "Restart bar and Dock"),
        "update.config.hyprland": label("重载 Sway 配置", "Reload Sway config"),
        "appearance.windows.transparency.glassy": label("玻璃感（无模糊）", "Glass (no blur)"),
        "appearance.workspace-layout.dwindle": label("自动分屏", "Auto split"),
        "appearance.workspace-layout.floating": label("浮动窗口", "Floating"),
        "appearance.workspace-layout.default": label("按 Sway 配置", "Follow Sway"),
    })
    for name in ("about", "screensaver"):
        for choice in ("text", "image", "default"):
            result[f"appearance.branding.{name}.{choice}"] = ""
    for kind, programs in APPS.items():
        for key, exe in programs.items():
            if shutil.which(exe):
                result.setdefault(f"setup.default.{kind}.{key}", "")
    for name in TOGGLES:
        for suffix in ("on", "off"):
            result[f"trigger.toggle.{name}-{suffix}"] = ""
    if (ZONE / "zone.tab").is_file():
        result["setup.region.timezone"] = ""
    if shutil.which("fcitx5-configtool"):
        result["setup.keyboard.input-methods"] = "Fcitx 5"
    if os.environ.get("OMARCHY_RUNTIME_KIND") != "proot-app" and Path("/usr/sbin/sshd").is_file():
        result["setup.security.sshd"] = ""
    return result


def is_on(name):
    if name in TOGGLES:
        active = (INDICATORS / TOGGLES[name]).is_file()
        return not active if name == "notifications" else active
    return preferences().get(name, name == "gaps") is True


def state(key):
    group, _, choice = key.rpartition(".")
    if group in ("trigger.toggle", "appearance.windows") and choice.endswith(("-on", "-off")):
        name, suffix = choice.rsplit("-", 1)
        if name in (*TOGGLES, "gaps", "one-window-ratio"):
            return (suffix == "on") != is_on(name), False
    if group.startswith("setup.default."):
        kind = group.rsplit(".", 1)[1]
        return True, default_command(kind) == APPS[kind][choice]
    if group == "appearance.windows.transparency":
        return True, choice == preferences().get("opacity", "opaque")
    if group == "appearance.workspace-layout":
        return True, choice == preferences().get("layout", "default")
    if group.startswith("appearance.branding."):
        brand = preferences().get(group.rsplit(".", 1)[1])
        return True, choice == (brand.get("kind") if isinstance(brand, dict) else "default")
    return True, False


def sway(command):
    result = subprocess.run(["swaymsg", "-r", command], capture_output=True, text=True, timeout=4)
    if result.returncode or not all(item["success"] for item in json.loads(result.stdout)):
        raise ValueError("Sway: " + command)


def tree():
    return json.loads(subprocess.check_output(["swaymsg", "-r", "-t", "get_tree"], timeout=4))


def nodes(node, floating=False):
    yield node, floating
    for child in node["nodes"]:
        yield from nodes(child, floating)
    for child in node["floating_nodes"]:
        yield from nodes(child, True)


def apply_windows(settings, event=None):
    """Use real Sway containers, excluding layer-shell menus, panels and the Dock."""
    change = (event or {}).get("change")
    new = (event or {}).get("container", {}).get("id") if change == "new" else None
    layout = settings.get("layout")
    opacity = {"transparent": "0.92", "glassy": "0.78", "opaque": "1"}.get(str(settings.get("opacity")))
    gaps = settings.get("gaps", True)
    square = settings.get("one-window-ratio")
    if event is None and ("gaps" in settings or square is not None):
        inner, outer = (5, 10) if gaps else (0, 0)
        sway(f"gaps inner all set {inner}; gaps outer all set {outer}")
    if not (opacity or square or layout in ("floating", "dwindle")):
        return
    for workspace, _ in nodes(tree()):
        if workspace["type"] != "workspace" or workspace["name"].startswith("__"):
            continue
        tiled = []
        for win, floating in nodes(workspace):
            if not (win.get("app_id") or win.get("window")):
                continue
            target = f"[con_id={int(win['id'])}] "
            if not floating:
                tiled.append(win)
            if event is None or new == win["id"]:
                if opacity:
                    sway(target + "opacity set " + opacity)
                if layout == "floating" and new and not floating:
                    sway(target + "floating enable")
            if layout == "dwindle" and win["focused"] and not floating and change in (None, "new", "focus"):
                sway(target + ("split h" if win["rect"]["width"] >= win["rect"]["height"] else "split v"))
        if square and any(w.get("focused") for w, _ in nodes(workspace)):
            width, height = workspace["rect"]["width"], workspace["rect"]["height"]
            extra = max(0, (width - height) // 2) if len(tiled) == 1 else 0
            sway(f"gaps horizontal current set {extra + (10 if gaps else 0)}")


def needs_watch(settings):
    return (settings.get("opacity") in ("transparent", "glassy") or settings.get("one-window-ratio") is True
            or settings.get("layout") in ("floating", "dwindle"))


def watch():
    # One subscriber per compositor socket. On logout swaymsg exits on its own.
    import hashlib
    socket = os.environ["SWAYSOCK"]
    key = hashlib.sha256(socket.encode()).hexdigest()[:20]
    with open("/tmp/omarchy-windows-" + key + ".lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        cmd = ["swaymsg", "-r", "-m", "-t", "subscribe", '["window","workspace"]']
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True) as proc:
            try:
                for line in proc.stdout:
                    event = json.loads(line)
                    settings = preferences()
                    if not needs_watch(settings):
                        break
                    if event.get("change") in ("new", "close", "focus", "floating", "move"):
                        try:
                            apply_windows(settings, event)
                        except (ValueError, subprocess.SubprocessError):
                            continue  # A short-lived window already closed.
            finally:
                proc.terminate()


def restore():
    settings = preferences()
    if settings:
        apply_windows(settings)
        if needs_watch(settings):
            subprocess.Popen([sys.executable, "-B", __file__, "watch"], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def choose(menu, name, labels, title, current=None):
    if current is None:
        current = preferences().get(name)
    choices = {v + ("  ✓" if current == k else ""): k for k, v in labels.items()}
    row = menu["wofi_pick"](title + "…", list(choices), 375, min(470, len(choices)*38+95))
    if row in choices:
        save(name, choices[row])
        menu["refresh_chrome"]()


def execute(key, menu):
    tr, env, engine = menu["tr"], menu["wl_env"](), menu["theme_engine"]()
    group, _, value = key.rpartition(".")
    if group == "trigger.toggle":
        name, suffix = value.rsplit("-", 1)
        if is_on(name) != (suffix == "on"):
            subprocess.run(["/usr/local/bin/omarchy-indicator", "toggle", TOGGLES[name]], env=env, check=True)
    elif key in PANELS:
        subprocess.Popen(["/usr/local/bin/omarchy-panel", PANELS[key]], env={**env, "GDK_BACKEND":"wayland"})
    elif key == "appearance.icons":
        choose(menu, "icons", {n:n for n in icons()}, tr("图标", "Icons"), engine["desktop_icons"]() or "Papirus-Dark")
    elif key == "setup.region.formats":
        formats = {None:tr("跟随语言", "Follow language")}
        for code, locale in engine["desktop_languages"]().items():
            if locale != "C.UTF-8":
                formats[locale] = "中文（中国）" if code == "zh-CN" else "English (US)"
        choose(menu, "formats", formats, tr("日期和数字格式", "Date and number formats"))
    elif key == "setup.region.timezone":
        choose(menu, "timezone", {None:tr("跟随系统", "System default"), **{n:n for n in zones()}}, tr("时区", "Time zone"))
    elif key in DOCS:
        subprocess.Popen([default_command("browser"), DOCS[key]], env=env)
    elif group.startswith("setup.default."):
        kind = group.rsplit(".", 1)[-1]
        save(kind, APPS[kind][value])
    elif key == "setup.keyboard.input-methods":
        subprocess.Popen(["fcitx5-configtool"], env=env)
    elif key == "setup.git":
        menu["run_in_terminal"]("Git", "GIT_EDITOR=" + default_command("editor") + " git config --global --edit")
    elif key in ("setup.keyboard.keybindings", "setup.config.hyprland", "setup.config.xcompose"):
        path = HOME / (".XCompose" if value == "xcompose" else ".config/sway/config")
        editor = default_command("editor")
        cmd = [editor, str(path)]
        if editor in ("nvim", "vim", "hx", "emacs"):
            cmd = [default_command("terminal"), "-e", *cmd]
        subprocess.Popen(cmd, env=env)
    elif group.startswith("appearance.branding.") or key in ("system.screensaver", "system.about"):
        brand(key, tr, engine)
    elif key == "update.config.hyprland":
        # Use the same serialized reload as the keyboard panel. A bare reload
        # can spawn an additional swaybg with no image and drop window policies.
        subprocess.run(["/usr/local/bin/omarchy-theme-engine.py", "restore"], env=env, check=True)
    elif key in ("update.process.shell", "update.config.dock"):
        if key == "update.process.shell":
            menu["refresh_chrome"]()
        subprocess.Popen(["/usr/local/bin/omarchy-dock", "start"], env=env)
    elif group in ("appearance.windows", "appearance.windows.transparency", "appearance.workspace-layout"):
        if group == "appearance.windows":
            name, value = value.rsplit("-", 1)
            value = value == "on"
        else:
            name = "opacity" if group.endswith(".transparency") else "layout"
        old = preferences().get(name)
        save(name, value)
        try:
            subprocess.run([sys.executable, "-B", __file__, "restore"], env=env, check=True, timeout=7)
        except (OSError, subprocess.SubprocessError):
            save(name, old)
            raise
    else:
        raise ValueError(key)


def prepare_dialog(dialog, title, entry=None, grid=False):
    """Style the GTK menu dialogs and give Sway a bounded floating container."""
    from gi.repository import Gtk, Gdk, GLib
    import re
    engine = runpy.run_path(str(Path(__file__).resolve().with_name("omarchy-theme-engine.py")))
    colors = engine["parse_toml"](str(HOME / ".config/omarchy/current/theme/colors.toml"))
    def color(key, default):
        value = colors.get(key, "")
        return value if re.fullmatch(r"#[a-fA-F0-9]{6}", value) else default

    bg = color("background", "#1a1b26")
    fg = color("foreground", "#c0caf5")
    accent = color("accent", "#7aa2f7")
    Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
    css = Gtk.CssProvider()
    css.load_from_data(engine["desktop_css"](f"""
        dialog {{ background-color: {bg}; color: {fg}; font-family: 'JetBrainsMono Nerd Font', sans-serif; }}
        dialog button, dialog entry {{ background-image: none; background-color: alpha({fg}, .08);
            border: 1px solid alpha({fg},.38); border-radius: 0; padding: 6px 12px; color: {fg}; }}
        dialog button:hover, dialog entry:focus {{ border-color: {accent}; }}
        #menu-title {{ color: {accent}; font-size: 14px; }}
    """).encode())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def cancel(_widget, event):
        if event.keyval == Gdk.KEY_Escape:
            dialog.response(Gtk.ResponseType.CANCEL)
            return True
        return False
    dialog.connect("key-press-event", cancel)
    if entry is not None:
        entry.connect("key-press-event", cancel)
        dialog.set_border_width(16)
        dialog.set_default_size(*((560, 395) if grid else (460, 174)))
        dialog.set_resizable(False)
        entry.set_valign(Gtk.Align.CENTER)
        heading = Gtk.Label(label=title, xalign=0)
        heading.set_name("menu-title")
        box = dialog.get_content_area()
        box.pack_start(heading, False, False, 4)
        box.reorder_child(heading, 0)

    def float_own_window():
        if dialog.get_mapped() and os.environ.get("SWAYSOCK"):
            size = "460 px height 174 px" if entry is not None else "830 px height 520 px"
            if grid:
                size = "560 px height 395 px"
            try:
                subprocess.run(["swaymsg", "-q", f"[pid={os.getpid()}] floating enable, "
                                f"resize set width {size}, move position center"], timeout=2)
            except (OSError, subprocess.SubprocessError):
                pass
        return False
    dialog.connect("map", lambda *_: GLib.timeout_add(120, float_own_window))


def brand(key, tr, engine):
    """Preview a local logo. No copying or changing the image's original artwork."""
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, Gdk, GdkPixbuf, GLib
    name = "about" if ".about" in key else "screensaver"
    title = tr("关于", "About") if name == "about" else tr("屏幕保护", "Screensaver")
    if key.startswith("appearance.branding."):
        kind = key.rsplit(".", 1)[-1]
        if kind == "default":
            save(name, None)
        elif kind == "text":
            dialog = Gtk.Dialog(title=title, flags=Gtk.DialogFlags.MODAL)
            dialog.add_buttons(tr("取消", "Cancel"), Gtk.ResponseType.CANCEL, tr("应用", "Apply"), Gtk.ResponseType.OK)
            old = preferences().get(name)
            text = old.get("text") if isinstance(old, dict) and old.get("kind") == "text" else "Omarchy"
            entry = Gtk.Entry(text=text, max_length=80, activates_default=True, margin=18)
            dialog.set_default_response(Gtk.ResponseType.OK)
            dialog.get_content_area().add(entry)
            prepare_dialog(dialog, title, entry)
            dialog.show_all()
            ok = dialog.run() == Gtk.ResponseType.OK
            text = entry.get_text().strip()
            dialog.destroy()
            if not ok or not text:
                return
            save(name, {"kind": "text", "text": text})
        else:
            dialog = Gtk.FileChooserDialog(title=title, action=Gtk.FileChooserAction.OPEN)
            dialog.add_buttons(tr("取消", "Cancel"), Gtk.ResponseType.CANCEL, tr("应用", "Apply"), Gtk.ResponseType.OK)
            images = Gtk.FileFilter()
            images.set_name("PNG / JPEG / WebP")
            for mime in ("image/png", "image/jpeg", "image/webp"):
                images.add_mime_type(mime)
            dialog.add_filter(images)
            prepare_dialog(dialog, title)
            path = dialog.get_filename() if dialog.run() == Gtk.ResponseType.OK else None
            dialog.destroy()
            if not path:
                return
            if not Path(path).is_file() or Path(path).stat().st_size > 16 * 1024 * 1024:
                raise ValueError(tr("请选择 16 MiB 以内的图片", "Choose an image up to 16 MiB"))
            try:
                GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 320, 160, True)
            except GLib.Error as exc:
                raise ValueError(tr("图片无法读取", "Cannot load image")) from exc
            save(name, {"kind": "image", "path": path})
    saved = preferences().get(name)
    saved = saved if isinstance(saved, dict) else {}
    window = Gtk.Window(title=title)
    window.connect("destroy", lambda *_: Gtk.main_quit())
    window.connect("key-press-event", lambda *_: window.destroy())
    window.connect("button-press-event", lambda *_: window.destroy())
    window.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin=36)
    box.set_halign(Gtk.Align.CENTER)
    box.set_valign(Gtk.Align.CENTER)
    window.add(box)
    css = Gtk.CssProvider()
    css.load_from_data(engine["desktop_css"](
        "window {background: #161821;} label {font-family: 'JetBrainsMono Nerd Font', sans-serif; color: #d8dfeb;} #brand {font-size: 28px; font-weight: bold;}").encode())
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    logo = None
    if saved.get("kind") == "image" and isinstance(saved.get("path"), str):
        try:
            logo = Gtk.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(saved["path"], 340, 190, True))
        except GLib.Error:
            pass
    if logo is None:
        logo = Gtk.Label(label=str(saved.get("text") or "Omarchy"), wrap=True, max_width_chars=35)
        logo.set_name("brand")
    box.add(logo)
    if name == "about":
        version = subprocess.check_output(["dpkg-query", "-W", "-f=" + "$" + "{Version}", "omarchy-android-desktop"],
                                          text=True, timeout=4)
        os_info = __import__("platform").freedesktop_os_release()
        box.add(Gtk.Label(label=os_info["PRETTY_NAME"] + "  ·  " + os.uname().machine + "\nOmarchy Android  " + version,
                          justify=Gtk.Justification.CENTER))
    else:
        window.fullscreen()
        def animate():
            box.set_margin_top((box.get_margin_top()+32) % 192)
            return True
        GLib.timeout_add_seconds(6, animate)
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    if sys.argv[1:] == ["restore"]:
        restore()
    elif sys.argv[1:] == ["watch"]:
        watch()
    else:
        raise SystemExit(2)
