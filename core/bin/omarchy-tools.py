#!/usr/bin/env python3
"""User-initiated desktop tools for the Android Sway session."""

import ctypes as ct
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import select
import socket
import struct
import runpy
import zipfile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import signal
import subprocess
import sys
import tempfile
import time

HOME = Path.home()
STATE = ".local/state/omarchy/desktop-tools"
RECORD = "trigger.capture.screenrecord."
ACTIONS = {
    "trigger." + leaf for leaf in (
        "toggle.screensaver-on", "toggle.screensaver-off", "toggle.crash-capture-on", "toggle.crash-capture-off",
        "reminder.set", "reminder.show", "reminder.clear", "emoji", "clipboard-history",
        "capture.screenshot", "capture.color", "capture.text", "capture.qr",
        "capture.screenrecord.no-audio", "capture.screenrecord.desktop-audio",
        "capture.screenrecord.microphone", "capture.screenrecord.webcam", "capture.screenrecord.stop",
        "transcode", "share.clipboard", "share.file", "share.folder", "share.receive",
        "tests.network-speedtest", "tests.disk-speedtest",
    )
}


def recording():
    lock = HOME / STATE / "capture.lock"
    try:
        if not lock.is_file() or lock.is_symlink():
            return False
        with lock.open("rb") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        pass
    return False


def camera_available():
    # Android protects /dev with SELinux. Even stat() can raise PermissionError.
    if os.environ.get("OMARCHY_RUNTIME_KIND") == "proot-app":
        return False
    try:
        return Path("/dev/video0").is_char_device() and os.access("/dev/video0", os.R_OK)
    except OSError:
        return False


def routes(english=False):
    result = dict.fromkeys(sorted(ACTIONS), "")
    result["trigger.clipboard-history"] = "Clipboard history (manual)" if english else "剪贴板历史（手动保存）"
    result["trigger.tests.network-speedtest"] = "Download test · 5 MB" if english else "下载测速 · 5 MB"
    result["trigger.tests.disk-speedtest"] = "Storage test · 16 MiB" if english else "存储测速 · 16 MiB"
    if not shutil.which("tesseract"):
        result["trigger.capture.text"] = "Text · Set up OCR" if english else "文字识别 · 配置 OCR"
    if recording():
        for name in ("no-audio", "desktop-audio", "microphone", "webcam"):
            del result[RECORD + name]
    else:
        del result[RECORD + "stop"]
        if not camera_available():
            del result[RECORD + "webcam"]
    if not shutil.which("localsend"):
        staging = os.environ.get("OMARCHY_RUNTIME_KIND") == "proot-app" and HOME == Path("/root")
        for kind, zh, en in (("file", "文件中转 · 复制文件", "Stage a file for Android"),
                             ("folder", "文件中转 · 文件夹 ZIP", "Stage a folder ZIP for Android"),
                             ("receive", "文件中转 · 打开收件目录", "Open Android transfer folder")):
            if staging and (kind != "receive" or shutil.which("thunar")):
                result["trigger.share." + kind] = en if english else zh
            else:
                del result["trigger.share." + kind]
        if staging and qr_available():
            result["trigger.share.clipboard"] = "Text QR · Paste manually" if english else "文字二维码 · 手动粘贴"
        else:
            del result["trigger.share.clipboard"]
    for kind, zh, en in (("screensaver", "闲置屏保 · 5 分钟", "Idle screensaver · 5 min"),
                          ("crash-capture", "菜单故障计数 · 本会话", "Menu error counts · session")):
        key = "trigger.toggle." + kind
        result.pop(key + "-on")
        result.pop(key + "-off")
        if wayland_socket() is None:
            continue
        enabled = request(kind, b"?") is not None
        if enabled or kind != "screensaver" or idle_supported():
            suffix = "-off" if enabled else "-on"
            if english:
                result[key + suffix] = ("Disable " if enabled else "Enable ") + en
            else:
                result[key + suffix] = ("关闭" if enabled else "开启") + zh
    return result


def private_dir(relative):
    """Only create directories inside the guest home, never under a redirected parent."""
    directory = HOME
    for part in Path(relative).parts:
        if part in ("..", "/"):
            raise ValueError("Invalid destination")
        directory /= part
        if directory.is_symlink():
            raise ValueError("Linked destination")
        directory.mkdir(mode=0o700, exist_ok=True)
    return directory


def output_file(folder, suffix):
    directory = private_dir(folder + "/Omarchy")
    name = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4) + suffix
    return directory / name


def save_new(path, data):
    with path.open("xb") as stream:
        os.fchmod(stream.fileno(), 0o600)
        stream.write(data)


def notify(env, title, body):
    subprocess.run(["notify-send", "-a", "Omarchy", "--", title, body], env=env,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4, check=True)


def gtk():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    return Gtk


def dialog_english():
    import runpy
    engine = Path(__file__).resolve().with_name("omarchy-theme-engine.py")
    return runpy.run_path(str(engine))["desktop_language"]() == "en"


def emoji_choices(query):
    import unicodedata
    common = "😀😄😂🥹😊😍😘😎🙂😉😅🤣🥰🤗😭🤔👍👎👏🤝🙏💪👌👋❤💕🔥🎉✨✅🚀🌙"
    words = {"笑":"smil", "爱":"heart", "心":"heart", "哭":"cry", "猫":"cat", "狗":"dog",
             "手":"hand", "月":"moon", "赞":"thumbs up", "火":"fire", "花":"flower"}
    query = words.get(query.strip(), query.strip().casefold())
    choices = dict.fromkeys(common)
    for first, last in ((0x1F600,0x1F64F),(0x1F300,0x1F5FF),(0x1F680,0x1F6FF),
                        (0x1F900,0x1F9FF),(0x1FA70,0x1FAFF),(0x2600,0x27BF)):
        choices.update(dict.fromkeys(map(chr, range(first, last+1))))
    results = []
    for glyph in choices:
        label = unicodedata.name(glyph, "")
        if label and (query == glyph or query in label.casefold()):
            results.append((glyph, label.title()))
    return results


def style_dialog(dialog, entry=None, grid=False):
    import runpy
    helper = Path(__file__).resolve().with_name("omarchy-menu-actions.py")
    runpy.run_path(str(helper))["prepare_dialog"](dialog, dialog.get_title(), entry, grid=grid)


def prompt_text(prompt, accept, example=""):
    Gtk = gtk()
    dialog = Gtk.Dialog(title=prompt, modal=True)
    try:
        dialog.add_button(("Cancel" if dialog_english() else "取消"), Gtk.ResponseType.CANCEL)
        dialog.add_button(accept, Gtk.ResponseType.OK)
        entry = Gtk.Entry()
        entry.set_placeholder_text(example)
        entry.set_width_chars(32)
        entry.set_max_length(200)
        # Sway + Gtk can leave the default button unfocused after IME input.
        entry.connect("activate", lambda *_: dialog.response(Gtk.ResponseType.OK))
        dialog.get_content_area().pack_start(entry, True, True, 12)
        style_dialog(dialog, entry)
        dialog.show_all()
        return entry.get_text().strip() if dialog.run() == Gtk.ResponseType.OK else ""
    finally:
        dialog.destroy()


def select_file(title, folder=False):
    Gtk = gtk()
    action = Gtk.FileChooserAction.SELECT_FOLDER if folder else Gtk.FileChooserAction.OPEN
    dialog = Gtk.FileChooserDialog(title=title, action=action)
    try:
        dialog.add_buttons(("Cancel" if dialog_english() else "取消"), Gtk.ResponseType.CANCEL, ("Open" if dialog_english() else "打开"), Gtk.ResponseType.OK)
        dialog.set_local_only(True)
        style_dialog(dialog)
        if dialog.run() != Gtk.ResponseType.OK:
            return None
        name = dialog.get_filename()
        if name:
            item = Path(name)
            if item.is_absolute() and (item.is_dir() if folder else item.is_file()):
                return item
    finally:
        dialog.destroy()


def reminder_zone(env):
    # Sway can outlive a change to the desktop's regional settings.
    name = env.get("TZ")
    if name:
        try:
            return ZoneInfo(name)
        except (ValueError, ZoneInfoNotFoundError):
            pass  # Legacy TZ strings still use the process's local clock.
    return None


def delay_seconds(text, now):
    duration = re.fullmatch(r"([1-9][0-9]{0,4})(m|h|d)?", text.lower())
    if duration:
        delay = int(duration[1]) * {"m": 60, "h": 3600, "d": 86400}[duration[2] or "m"]
        if delay <= 31 * 86400:
            return delay
    if re.fullmatch(r"(?:[01]?\d|2[0-3]):[0-5]\d", text):
        hour, minute = map(int, text.split(":"))
        then = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if then <= now:
            then += dt.timedelta(days=1)
        # The stored deadline has whole-second precision. Truncating the
        # difference instead would turn 18:30 into 18:29:59.
        return int(then.timestamp()) - int(now.timestamp())
    raise ValueError("Invalid time")


def reminder_data(path):
    if path.is_symlink() or not path.is_file() or not re.fullmatch(r"reminder-[0-9a-f]{24}\.json", path.name):
        raise ValueError("Unexpected reminder")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not (isinstance(data, dict) and data.get("version") == 1 and
            isinstance(data.get("when"), int) and 0 < data["when"] < 1 << 34 and
            isinstance(data.get("text"), str) and 0 < len(data["text"]) <= 200):
        raise ValueError("Invalid reminder")
    return data


def reminders():
    folder = private_dir(STATE)
    result = []
    for path in folder.glob("reminder-*.json"):
        try:
            result.append((path, reminder_data(path)))
        except (OSError, ValueError):
            continue
    return sorted(result, key=lambda pair: pair[1]["when"])


def run_reminder(filename):
    """A second launch cannot duplicate a pending notification. Clearing cancels the wait."""
    if not re.fullmatch(r"reminder-[0-9a-f]{24}\.json", filename):
        return
    path = private_dir(STATE) / filename
    data = reminder_data(path)
    with path.open("rb") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        while path.exists() and not path.is_symlink() and os.path.samestat(path.stat(), os.fstat(lock.fileno())):
            seconds = data["when"] - time.time()
            if seconds > 0:
                time.sleep(min(seconds, 30))
                continue
            if reminder_data(path) == data:
                notify(dict(os.environ), "Omarchy · " + ("Reminder" if data.get("english") else "提醒"), data["text"])
                if path.exists() and not path.is_symlink() and os.path.samestat(path.stat(), os.fstat(lock.fileno())):
                    path.unlink()
            break


def schedule(path, env):
    subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()), "remind", path.name],
                     env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def resume(env):
    if auto_saver_enabled():
        start_monitor("screensaver", env)
    for path, _ in reminders():
        schedule(path, env)


def decode_qr(pgm):
    """Use libzbar shipped by Noble. Enable QR alone and don't log decoded contents."""
    match = re.match(rb"P5\s+(\d+)\s+(\d+)\s+255\s", pgm)
    if not match:
        raise ValueError("Invalid grayscale image")
    width, height = map(int, match.groups())
    data = pgm[match.end():]
    if not 0 < width * height == len(data) <= 32 * 1024 * 1024:
        raise ValueError("Invalid grayscale size")
    lib = ct.CDLL("libzbar.so.0")
    ptr, integer, uint, ulong = ct.c_void_p, ct.c_int, ct.c_uint, ct.c_ulong

    def call(name, result, types, *args):
        func = getattr(lib, "zbar_" + name)
        func.restype, func.argtypes = result, types
        return func(*args)

    scanner = call("image_scanner_create", ptr, [])
    image = call("image_create", ptr, [])
    try:
        if not scanner or not image:
            raise OSError("QR initialization failed")
        for symbol, enabled in ((0, 0), (64, 1)):
            if call("image_scanner_set_config", integer, [ptr, integer, integer, integer], scanner, symbol, 0, enabled):
                raise OSError("QR setup failed")
        call("image_set_format", None, [ptr, ulong], image, int.from_bytes(b"Y800", "little"))
        call("image_set_size", None, [ptr, uint, uint], image, width, height)
        call("image_set_data", None, [ptr, ct.c_char_p, ulong, ptr], image, data, len(data), None)
        if call("scan_image", integer, [ptr, ptr], scanner, image) != 1:
            return b""
        symbol = call("image_first_symbol", ptr, [ptr], image)
        if not symbol or call("symbol_get_type", integer, [ptr], symbol) != 64:
            return b""
        length = call("symbol_get_data_length", uint, [ptr], symbol)
        address = call("symbol_get_data", ptr, [ptr], symbol)
        return ct.string_at(address, length) if address and 0 < length <= 32768 else b""
    finally:
        if image:
            call("image_destroy", None, [ptr], image)
        if scanner:
            call("image_scanner_destroy", None, [ptr], scanner)


class Tools:
    def __init__(self, menu):
        self.menu = menu
        self.pick = menu["wofi_pick"]
        self.tr = menu["tr"]
        self.env = menu["wl_env"]()

    def info(self, text):
        self.pick("Omarchy", [text], 540, 165)

    def confirm(self, title, action):
        return self.pick(title, [self.tr("取消", "Cancel"), action], 535, 210) == action

    def run(self, *args, data=None, timeout=15):
        return subprocess.run(list(args), input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              env=self.env, timeout=timeout, check=True).stdout

    def copy(self, data, mime="text/plain;charset=utf-8", sensitive=False):
        # wl-copy forks a server. Its inherited stdout must not keep a capture pipe open.
        args = ["wl-copy", "--type", mime]
        if sensitive:
            args.append("--paste-once")
        subprocess.run(args, input=data, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       env=self.env, check=True, timeout=5)
        self.info(self.tr("已复制到剪贴板", "Copied to clipboard"))

    def reminder(self, choice):
        tr = self.tr
        zone = reminder_zone(self.env)
        records = reminders()
        if choice == "set":
            raw = prompt_text(tr("提醒时间（分钟、小时或时刻）", "Delay or local time"), tr("下一步", "Next"), "15m / 2h / 18:30")
            if not raw:
                return
            try:
                now = dt.datetime.fromtimestamp(time.time(), zone)
                when = int(now.timestamp()) + delay_seconds(raw, now)
            except ValueError:
                return self.info(tr("请输入 1 分钟至 31 天，或 24 小时制时刻", "Use 1m to 31d or a 24-hour time"))
            message = prompt_text(tr("提醒内容", "Reminder"), tr("保存", "Save"))
            if not message:
                return
            item = dict(version=1, text=message, when=when, english=tr(False, True))
            path = private_dir(STATE) / ("reminder-" + secrets.token_hex(12) + ".json")
            save_new(path, json.dumps(item, ensure_ascii=False).encode())
            schedule(path, self.env)
            self.info(dt.datetime.fromtimestamp(when, zone).strftime("%m-%d %H:%M") +
                      tr(" · 需桌面运行", " · Desktop must be running"))
        elif not records:
            self.info(tr("没有待办提醒", "No pending reminders"))
        elif choice == "show":
            rows = []
            for path, item in records:
                schedule(path, self.env)
                rows.append(dt.datetime.fromtimestamp(item["when"], zone).strftime("%m-%d %H:%M  ") + item["text"])
            self.pick(tr("提醒", "Reminders"), rows, 510, min(440, 108 + 40 * len(rows)))
        elif self.confirm(tr("清空已列入的提醒？", "Clear all pending reminders?"), tr("清空", "Clear")):
            for path, item in records:
                if path.exists() and reminder_data(path) == item:
                    path.unlink()

    def capture(self, choice):
        tr = self.tr
        if choice == "text" and not shutil.which("tesseract"):
            if self.confirm(tr("搜索 tesseract-ocr，中文另装 tesseract-ocr-chi-sim",
                               "Find tesseract-ocr and optionally tesseract-ocr-chi-sim"),
                            tr("打开 Ubuntu 软件包搜索", "Search Ubuntu packages")):
                self.menu["execute_item_action"]("install.package", {}, "Ubuntu")
            return
        region = choice != "screenshot"
        clipboard = False
        if not region:
            items = [tr("全屏 · 保存到图片", "Full screen · Save to Pictures"),
                     tr("区域 · 保存到图片", "Region · Save to Pictures"),
                     tr("全屏 · 复制", "Full screen · Copy"), tr("区域 · 复制", "Region · Copy")]
            answer = self.pick(tr("截图", "Screenshot"), items, 420, 260)
            if answer not in items:
                return
            region, clipboard = items.index(answer) % 2 == 1, items.index(answer) >= 2
        args = ["grim"]
        if region:
            try:
                rectangle = self.run("slurp", *(["-p"] if choice == "color" else []), timeout=90).decode().strip()
            except subprocess.CalledProcessError:
                return
            if not re.fullmatch(r"-?\d+,-?\d+ [1-9]\d*x[1-9]\d*", rectangle):
                return
            args += ["-g", rectangle]
        time.sleep(0.15)
        png = self.run(*args, "-")
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Missing image")
        if choice == "screenshot":
            if clipboard:
                return self.copy(png, "image/png")
            target = output_file("Pictures", ".png")
            save_new(target, png)
            return self.info("~/" + str(target.relative_to(HOME)))
        if choice == "color":
            rgb = self.run("convert", "png:-", "-resize", "1x1!", "-depth", "8", "rgb:-", data=png)
            if len(rgb) != 3:
                raise ValueError("Invalid pixel")
            color = "#" + rgb.hex().upper()
            if self.confirm(color, tr("复制颜色", "Copy color")):
                self.copy(color.encode())
            return
        if choice == "qr":
            if shutil.which("zbarimg"):
                try:
                    data = self.run("zbarimg", "-q", "--raw", "-Sdisable", "-Sqrcode.enable", "-", data=png).rstrip(b"\n")
                except subprocess.CalledProcessError:
                    data = b""
            else:
                gray = self.run("convert", "png:-", "-colorspace", "Gray", "-depth", "8", "pgm:-", data=png)
                data = decode_qr(gray)
        else:
            languages = set(self.run("tesseract", "--list-langs").decode().splitlines())
            active = "+".join(k for k in ("chi_sim", "eng", "chi_tra") if k in languages)
            if not active:
                return self.info(tr("需英文或中文 OCR 语言包", "English or Chinese OCR data required"))
            data = self.run("tesseract", "stdin", "stdout", "--psm", "6", "-l", active, data=png, timeout=60).strip()
        if not data:
            return self.info(tr("未识别到内容，请重新框选", "No result. Try selecting the region again."))
        if self.confirm(tr("内容可能敏感，复制到剪贴板？", "Content may be sensitive. Copy?"), tr("复制", "Copy")):
            self.copy(data, sensitive=True)

    def emoji(self):
        # A GTK 3 entry popover inherits the pre-floating tiled allocation on
        # Sway. Keep results inside the dialog so they cannot extend off-screen.
        Gtk = gtk()
        title = self.tr("选择表情", "Choose emoji")
        dialog = Gtk.Dialog(title=title, modal=True)
        selected = []
        try:
            dialog.add_button(self.tr("取消", "Cancel"), Gtk.ResponseType.CANCEL)
            dialog.add_button(self.tr("复制", "Copy"), Gtk.ResponseType.OK)
            search = Gtk.SearchEntry()
            search.set_placeholder_text(self.tr("搜索表情或英文名称", "Search emoji by name"))
            grid = Gtk.Grid(row_spacing=4, column_spacing=4, column_homogeneous=True)
            content = dialog.get_content_area()
            content.pack_start(search, False, False, 6)
            content.pack_start(grid, False, False, 8)
            footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
            prev, count, nxt = Gtk.Button(label="←"), Gtk.Label(), Gtk.Button(label="→")
            for w in (prev, count, nxt):
                footer.pack_start(w, True, True, 0)
            content.pack_start(footer, False, False, 4)
            buttons = []
            def select(button):
                selected[:] = [button.get_label()]
                dialog.response(Gtk.ResponseType.OK)
            for pos in range(32):
                button = Gtk.Button()
                button.connect("clicked", select)
                buttons.append(button)
                grid.attach(button, pos % 8, pos // 8, 1, 1)
            page = 0
            def render(delta=0):
                nonlocal page
                matches = emoji_choices(search.get_text())
                pages = max(1, (len(matches) + 31) // 32)
                page = min(max(0, page + delta), pages - 1) if delta else 0
                prev.set_sensitive(page > 0)
                nxt.set_sensitive(page + 1 < pages)
                count.set_text(f"{page+1} / {pages}" if matches else self.tr("无结果", "No matches"))
                for i, button in enumerate(buttons, page*32):
                    glyph, label = matches[i] if i < len(matches) else ("", "")
                    button.set_label(glyph)
                    button.set_sensitive(bool(glyph))
                    button.set_tooltip_text(label)
            search.connect("changed", lambda *_: render())
            search.connect("activate", lambda *_: select(buttons[0]))
            prev.connect("clicked", lambda *_: render(-1))
            nxt.connect("clicked", lambda *_: render(1))
            render()
            style_dialog(dialog, search, grid=True)
            dialog.show_all()
            search.grab_focus()
            if dialog.run() == Gtk.ResponseType.OK:
                value = selected[0] if selected else buttons[0].get_label()
                if value:
                    dialog.hide()
                    self.copy(value.encode())
        finally:
            dialog.destroy()

    def clipboard_history(self):
        tr = self.tr
        folder = private_dir(STATE)
        path = folder / "clipboard.json"
        if path.is_symlink():
            raise ValueError("Linked history")
        original = path.read_bytes() if path.exists() else None
        entries = []
        if original is not None:
            obj = json.loads(original)
            if not (isinstance(obj, dict) and set(obj) == {"manual-v1"} and
                    isinstance(obj["manual-v1"], list) and len(obj["manual-v1"]) <= 20 and
                    all(isinstance(item, str) and len(item) <= 4096 for item in obj["manual-v1"])):
                raise ValueError("Unexpected history format")
            entries = obj["manual-v1"]
        add = tr("保存当前剪贴板文本（仅本机）", "Save current text on this device")
        clear = tr("清空手动保存的历史", "Clear manually saved history")
        items = {f"{n}. {' '.join(text.split())[:48]}": text for n, text in enumerate(entries, 1)}
        choice = self.pick(tr("手动历史 · 仅保留最近 20 条", "Manual history · Last 20 items"),
                           [add, *items] + ([clear] if entries else []), 520, min(440, 154 + len(entries)*40))
        if choice in items:
            return self.copy(items[choice].encode())
        if choice == add:
            if not self.confirm(tr("明文保存在 Ubuntu 中，请勿保存密钥或密码", "Plain text in Ubuntu. Do not store passwords."),
                                tr("保存文本", "Save text")):
                return
            value = self.run("wl-paste", "--no-newline", "--type", "text", timeout=4).decode()
            if not 0 < len(value) <= 4096:
                return self.info(tr("仅支持 1–4096 个字符", "Choose 1–4096 characters"))
            entries = [value] + [item for item in entries if item != value][:19]
        elif choice == clear and entries and self.confirm(clear, tr("清空", "Clear")):
            entries = []
        else:
            return
        with tempfile.TemporaryDirectory(dir=folder) as stage:
            temp = Path(stage) / "clipboard"
            save_new(temp, json.dumps({"manual-v1": entries}, ensure_ascii=False).encode())
            if path.is_symlink() or (path.read_bytes() if path.exists() else None) != original:
                raise ValueError("History changed")
            temp.replace(path)

    def share(self, choice):
        tr = self.tr
        app = shutil.which("localsend")
        if not app:
            return transfer(self, choice)
        args = [app]
        if choice in ("file", "folder"):
            item = select_file(tr("选择共享内容", "Choose an item"), choice == "folder")
            if not item:
                return
            args.append(str(item))
        title = tr("在 LocalSend 中手动粘贴并选择接收方", "Paste and choose the recipient in LocalSend") if choice == "clipboard" else tr(
            "启动局域网发现，传输需在 LocalSend 确认", "Enable LAN discovery. Confirm transfer in LocalSend.")
        if self.confirm(title, tr("打开 LocalSend", "Open LocalSend")):
            subprocess.Popen(args, env=self.env, start_new_session=True)

    def transcode(self):
        tr = self.tr
        item = select_file(tr("选择本地音视频文件", "Choose local media"))
        if not item:
            return
        formats = {
            "MP4 · H.264 + AAC": (".mp4", ["-map", "0:v:0", "-map", "0:a:0?", "-vf",
                "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart"]),
            "MP3 · 192 kb/s": (".mp3", ["-vn", "-c:a", "libmp3lame", "-b:a", "192k"]),
            "FLAC": (".flac", ["-vn", "-c:a", "flac"]),
        }
        choice = self.pick(tr("另存新文件，保留原件", "Save a new file. Keep the original."), list(formats), 435, 245)
        if choice not in formats:
            return
        suffix, flags = formats[choice]
        target = output_file("Videos" if suffix == ".mp4" else "Music", suffix)
        notify(self.env, "Omarchy", tr("正在转换，结束后显示保存位置", "Converting media…"))
        with tempfile.TemporaryDirectory(dir=target.parent) as stage:
            temp = Path(stage) / ("result" + suffix)
            self.run("ffmpeg", "-nostdin", "-v", "error", "-n", "-protocol_whitelist", "file,pipe",
                     "-i", str(item), *flags, str(temp), timeout=3600)
            if not temp.is_file() or not temp.stat().st_size:
                raise ValueError("Empty result")
            temp.chmod(0o600)
            runpy.run_path(str(Path(__file__).resolve().with_name("omarchy-noble.py")))["publish_new"](temp, target)
        self.info("~/" + str(target.relative_to(HOME)))

    def speed_test(self, kind):
        tr = self.tr
        if kind == "network-speedtest":
            if not self.confirm(tr("从 speed.cloudflare.com 下载 5 MB，可能耗费流量",
                                   "Download 5 MB from speed.cloudflare.com?"),
                                tr("开始下载测速", "Start download test")):
                return
            count, seconds = self.run("curl", "--disable", "--silent", "--fail", "--proto", "=https",
                                      "--output", os.devnull, "--max-filesize", "5000000", "--max-time", "30",
                                      "--write-out", "%{size_download} %{time_total}",
                                      "https://speed.cloudflare.com/__down?bytes=5000000", timeout=35).split()
            if int(count) != 5000000 or float(seconds) <= 0:
                raise ValueError("Incomplete sample")
            self.info(tr("下载", "Download") + f"  {40 / float(seconds):.2f} Mbps · 5 MB")
        elif self.confirm(tr("在 Ubuntu 私有目录临时写入 16 MiB", "Write 16 MiB temporarily in Ubuntu?"),
                          tr("开始存储测速", "Test storage")):
            block = os.urandom(1024 * 1024)
            with tempfile.TemporaryFile(dir=private_dir(STATE)) as stream:
                start = time.monotonic()
                for _ in range(16):
                    stream.write(block)
                stream.flush()
                os.fsync(stream.fileno())
                mid = time.monotonic()
                stream.seek(0)
                if any(stream.read(len(block)) != block for _ in range(16)):
                    raise ValueError("Readback failed")
                end = time.monotonic()
            self.info(tr("写入 / 读取（含缓存）", "Write / read (cached)") +
                      f"  {16 / (mid-start):.1f} / {16 / (end-mid):.1f} MiB/s")

    def record(self, mode):
        tr = self.tr
        if mode == "stop":
            return self.stop_recording()
        extra = []
        if mode == "webcam":
            if not camera_available():
                return self.info(tr("Ubuntu 无法访问 V4L2 摄像头，未录制", "No accessible V4L2 camera. Recording not started."))
            extra += ["-f", "v4l2", "-i", "/dev/video0"]
        audio = []
        if mode != "no-audio":
            audio.append("omarchy_out.monitor")
        if mode in ("microphone", "webcam"):
            audio.append("omarchy_mic")
        if audio:
            sources = {line.split()[1] for line in self.run("pactl", "list", "short", "sources").decode().splitlines()
                       if len(line.split()) >= 2}
            if not set(audio) <= sources:
                return self.info(tr("请先启用桌面音频和所需的麦克风转发", "Enable the required audio and microphone bridges first"))
            for source in audio:
                extra += ["-f", "pulse", "-i", source]
        display = self.env.get("DISPLAY", "")
        if not re.fullmatch(r":\d+(?:\.\d+)?", display):
            return self.info(tr("需要本地 X11 显示器", "A local X11 display is required"))
        label = {
            "no-audio": tr("录制整个桌面（静音）", "Record full desktop without audio"),
            "desktop-audio": tr("录制整个桌面和桌面声音", "Record full desktop and desktop audio"),
            "microphone": tr("录制桌面、桌面声音和麦克风", "Record desktop, audio and microphone"),
            "webcam": tr("录制桌面、声音、麦克风和摄像头", "Record desktop, audio, microphone and camera"),
        }[mode]
        if not self.confirm(label, tr("开始录制 · 最多 5 分钟或约 128 MiB", "Record · Up to 5 min or about 128 MiB")):
            return
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "x11grab", "-framerate", "15",
               "-i", display, *extra]
        even = "pad=ceil(iw/2)*2:ceil(ih/2)*2"
        filters = []
        if mode == "webcam":
            filters.append("[1:v]scale=200:-2[cam];[0:v][cam]overlay=W-w-12:H-h-12," + even + "[v]")
        else:
            cmd += ["-vf", even]
        if len(audio) == 2:
            first = 2 if mode == "webcam" else 1
            filters.append(f"[{first}:a][{first+1}:a]amix=inputs=2[a]")
            cmd += ["-filter_complex", ";".join(filters), "-map", "[v]" if mode == "webcam" else "0:v", "-map", "[a]"]
        cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-crf", "27",
                "-c:a", "aac", "-t", "300", "-fs", "134217728"]
        self.record_until_stopped(cmd)

    def stop_recording(self):
        tr = self.tr
        folder = private_dir(STATE)
        lock = folder / "capture.lock"
        if lock.is_file() and not lock.is_symlink():
            with lock.open("rb") as handle:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    token = handle.read().decode()
                    if re.fullmatch("[a-f0-9]{24}", token):
                        try:
                            save_new(folder / ("stop-" + token), b"")
                        except FileExistsError:
                            pass
                        return
        self.info(tr("没有正在进行的录屏", "No active recording"))

    def record_until_stopped(self, cmd):
        # Hold the exclusive lock in the process that launched FFmpeg. The stop
        # command only requests termination of this job, never signals a saved PID.
        tr = self.tr
        folder = private_dir(STATE)
        path = folder / "capture.lock"
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("Invalid recording lock")
        with path.open("a+b") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return self.info(tr("正在录制，请先停止", "Stop the current recording first"))
            token = secrets.token_hex(12)
            lock.seek(0)
            if not re.fullmatch(b"(?:[a-f0-9]{24})?", lock.read()):
                raise ValueError("Unexpected recording lock")
            lock.truncate(0)
            lock.write(token.encode())
            lock.flush()
            stop = folder / ("stop-" + token)
            target = output_file("Videos", ".mkv")
            notify(self.env, "Omarchy", tr("录屏即将开始 · 从录屏菜单停止", "Recording starts shortly. Stop in the recording menu."))
            time.sleep(1)
            with tempfile.TemporaryDirectory(dir=target.parent) as stage:
                temp = Path(stage) / "capture.mkv"
                with subprocess.Popen([*cmd, str(temp)], env=self.env, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
                    deadline = time.monotonic() + 305
                    try:
                        while process.poll() is None:
                            if stop.exists() or time.monotonic() >= deadline:
                                process.send_signal(signal.SIGINT)
                                break
                            time.sleep(0.25)
                        code = process.wait(timeout=10)
                    finally:
                        if process.poll() is None:
                            process.kill()
                        stop.unlink(missing_ok=True)
                if code not in (0, 255) or not temp.is_file() or not temp.stat().st_size:
                    return self.info(tr("录制失败，请检查 X11、音频权限和 FFmpeg", "Check X11, audio permissions and FFmpeg"))
                temp.chmod(0o600)
                runpy.run_path(str(Path(__file__).resolve().with_name("omarchy-noble.py")))["publish_new"](temp, target)
        self.info("~/" + str(target.relative_to(HOME)))


def execute(key, menu):
    if key not in ACTIONS:
        return False
    tools = Tools(menu)
    group, _, name = key.removeprefix("trigger.").partition(".")
    try:
        if group == "toggle":
            monitor_toggle(tools, *name.rsplit("-", 1))
        elif key.startswith(RECORD):
            tools.record(key.removeprefix(RECORD))
        elif group == "tests":
            tools.speed_test(name)
        elif group in ("capture", "reminder", "share"):
            getattr(tools, group)(name)
        else:
            getattr(tools, group.replace("-", "_"))()
    except (ImportError, OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        note_error(exc)
        tools.info(tools.tr("操作未完成，请检查依赖、权限和可用空间", "Check required tools, permissions and available space"))
    return True


def wayland_socket():
    directory = os.environ.get("XDG_RUNTIME_DIR", "/tmp")
    display = os.environ.get("WAYLAND_DISPLAY", "wayland-1")
    if not re.fullmatch(r"wayland-\d+", display):
        return None
    path = Path(directory) / display
    try:
        return path if path.is_socket() else None
    except OSError:
        return None


def endpoint(kind):
    path = wayland_socket()
    if path is None:
        raise OSError("No Wayland session")
    suffix = "idle" if kind == "screensaver" else "counts"
    return path.parent / f"om-{suffix}-{path.stat().st_ino:x}"


def request(kind, op):
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.4)
            sock.connect(str(endpoint(kind)))
            sock.sendall(op)
            result = sock.recv(64)
            return result if re.fullmatch(rb"\d+ \d+ \d+", result) else None
    except OSError:
        return None


def note_error(exc):
    """No exception messages, parameters, window titles, filenames, or log contents."""
    code = b"C" if isinstance(exc, subprocess.SubprocessError) else b"F" if isinstance(exc, OSError) else b"V"
    request("crash-capture", code)


def wire(obj, opcode, data):
    return struct.pack("=II", obj, (len(data) + 8) << 16 | opcode) + data


def event(sock):
    def read(n):
        data = bytearray()
        while len(data) < n:
            chunk = sock.recv(n - len(data))
            if not chunk:
                raise EOFError
            data.extend(chunk)
        return bytes(data)
    obj, header = struct.unpack("=II", read(8))
    size, op = (header >> 16) - 8, header & 65535
    if size < 0 or size % 4 or (obj == 1 and op == 0):
        raise OSError("Invalid Wayland event")
    return obj, op, read(size)


def subscribe_idle(sock):
    # wl_display.get_registry + sync. Bind only a seat and the v1 idle
    # notifier. No input events, keyboard objects or screen data are requested.
    sock.sendall(wire(1, 1, struct.pack("=I", 2)) + wire(1, 0, struct.pack("=I", 3)))
    available = {}
    while True:
        obj, op, data = event(sock)
        if obj == 3:
            break
        if obj == 2 and op == 0 and len(data) >= 12:
            ident, size = struct.unpack_from("=II", data)
            available.setdefault(data[8:8+size].rstrip(b"\0"), ident)
    for obj, iface in ((4, b"wl_seat"), (5, b"ext_idle_notifier_v1")):
        if iface not in available:
            raise OSError("Missing Wayland idle notifier")
        size = len(iface) + 1
        name = iface.ljust((size + 3) & ~3, b"\0")
        sock.sendall(wire(2, 0, struct.pack("=II", available[iface], size) + name + struct.pack("=II", 1, obj)))
    # get_idle_notification honors the compositor's idle inhibitors.
    sock.sendall(wire(5, 1, struct.pack("=III", 6, 300000, 4)) + wire(1, 0, struct.pack("=I", 7)))
    while event(sock)[0] != 7:
        pass


def idle_supported():
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.4)
            sock.connect(str(wayland_socket()))
            subscribe_idle(sock)
        return True
    except (OSError, EOFError, struct.error):
        return False


def monitor(kind):
    path = endpoint(kind)
    counters = {b"C": 0, b"F": 0, b"V": 0}
    saver = None
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as desktop, \
         socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server, \
         path.with_suffix(".lock").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        desktop.settimeout(1)
        desktop.connect(str(wayland_socket()))
        if kind == "screensaver":
            subscribe_idle(desktop)
        if path.is_socket():
            path.unlink()
        server.bind(str(path))
        try:
            server.listen(8)
            while True:
                ready, _, _ = select.select([desktop, server], [], [])
                if desktop in ready:
                    obj, op, _ = event(desktop)
                    if obj == 6 and op == 0 and (saver is None or saver.poll() is not None):
                        if not recording() and not (HOME / ".local/state/omarchy/indicators/awake").exists():
                            saver = subprocess.Popen([sys.executable, "-B", __file__, "saver"])
                    elif obj == 6 and op == 1 and saver and saver.poll() is None:
                        saver.terminate()
                        saver.wait(timeout=2)
                if server in ready:
                    conn, _ = server.accept()
                    with conn:
                        try:
                            conn.settimeout(0.3)
                            op = conn.recv(1)
                            if op in counters:
                                counters[op] += 1
                            conn.sendall(("%d %d %d" % tuple(counters.values())).encode())
                            if op == b"-":
                                return
                        except OSError:
                            pass
        except (EOFError, OSError):
            pass
        finally:
            if saver and saver.poll() is None:
                saver.terminate()
            path.unlink(missing_ok=True)


def auto_saver_enabled():
    path = HOME / STATE / "automatic-saver"
    try:
        return not path.is_symlink() and path.is_file() and path.stat().st_size == 8 and path.read_bytes() == b"idle-v1\n"
    except OSError:
        return False


def start_monitor(kind, env):
    if request(kind, b"?") is not None:
        return True
    child = subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()), "monitor", kind],
                             env=env, start_new_session=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(25):
        if request(kind, b"?") is not None:
            return True
        if child.poll() is not None:
            break
        time.sleep(0.06)
    return False


def monitor_toggle(tools, kind, value):
    tr = tools.tr
    enable = value == "on"
    if kind == "screensaver":
        flag = private_dir(STATE) / "automatic-saver"
        if enable:
            if not start_monitor(kind, tools.env):
                raise RuntimeError("No idle monitor")
            if not auto_saver_enabled():
                try:
                    save_new(flag, b"idle-v1\n")
                except OSError:
                    request(kind, b"-")
                    raise
        else:
            if auto_saver_enabled():
                flag.unlink()
            request(kind, b"-")
    elif enable:
        if not tools.confirm(tr("仅统计菜单错误次数，不收集日志和内容", "Count menu errors only. No logs or content."),
                             tr("本会话启用", "Enable for this session")):
            return
        if not start_monitor(kind, tools.env):
            raise RuntimeError("No session")
    else:
        result = request(kind, b"-")
        if result:
            counts = tuple(map(int, result.split()))
            tools.info(tr("已关闭 · 命令 %d / 文件 %d / 其他 %d",
                          "Stopped · Commands %d / Files %d / Other %d") % counts)


def qr_available():
    try:
        lib = ct.CDLL("libqrencode.so.4")
        return bool(lib.QRcode_encodeData and lib.QRcode_free)
    except (OSError, AttributeError):
        return False


def qr_matrix(data):
    class Code(ct.Structure):
        _fields_ = [("version", ct.c_int), ("width", ct.c_int), ("data", ct.POINTER(ct.c_ubyte))]
    lib = ct.CDLL("libqrencode.so.4")
    lib.QRcode_encodeData.argtypes = [ct.c_int, ct.c_char_p, ct.c_int, ct.c_int]
    lib.QRcode_encodeData.restype = ct.POINTER(Code)
    lib.QRcode_free.argtypes = [ct.POINTER(Code)]
    lib.QRcode_free.restype = None
    handle = lib.QRcode_encodeData(len(data), data, 0, 1)
    if not handle:
        raise ValueError("QR encoding failed")
    try:
        width = handle.contents.width
        pixels = bytearray(b"\xff" * ((width + 8) ** 2 * 3))
        for i, val in enumerate(handle.contents.data[:width * width]):
            if val & 1:
                y, x = divmod(i, width)
                offset = ((y + 4) * (width + 8) + x + 4) * 3
                pixels[offset:offset + 3] = b"\0\0\0"
        return width + 8, pixels
    finally:
        lib.QRcode_free(handle)


def show_qr(tools):
    tr = tools.tr
    text = prompt_text(tr("手动粘贴 · 请勿输入隐私信息", "Paste manually · Avoid private data"),
                       tr("显示二维码", "Show QR"))
    if not text:
        return
    width, pixels = qr_matrix(text.encode())
    Gtk = gtk()
    from gi.repository import GLib, GdkPixbuf
    pixbuf = GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(pixels)), GdkPixbuf.Colorspace.RGB,
                                            False, 8, width, width, 3 * width)
    n = width * max(1, 290 // width)
    dialog = Gtk.Dialog(title=tr("仅屏幕展示", "On-screen only"), modal=True)
    try:
        dialog.add_button(tr("关闭", "Close"), Gtk.ResponseType.CLOSE)
        image = Gtk.Image.new_from_pixbuf(pixbuf.scale_simple(n, n, GdkPixbuf.InterpType.NEAREST))
        dialog.get_content_area().add(image)
        style_dialog(dialog, grid=True)
        dialog.show_all()
        dialog.run()
    finally:
        dialog.destroy()


def stage_item(item, folder):
    # A folder is one new ZIP, never a recursive copy into Android storage.
    # Do not follow links or inspect hidden entries, devices, or special files.
    base = HOME / "Public/Omarchy"
    if not item.is_relative_to(HOME) or any(part.startswith(".") for part in item.relative_to(HOME).parts):
        raise ValueError("Choose a visible home item")
    if item.is_relative_to(base) or base.is_relative_to(item) or item.is_symlink() or item.resolve() != item:
        raise ValueError("Unsafe transfer path")
    if folder != item.is_dir():
        raise ValueError("Unexpected item")
    private_dir("Public/Omarchy")
    name = item.name + (".zip" if folder else "")
    target = base / name
    if os.path.lexists(target):
        target = base / (secrets.token_hex(4) + "-" + name)
    size = count = 0

    def failed(exc):
        raise exc

    def copy(source, stream):
        nonlocal size, count
        if source.is_symlink() or not source.is_file() or source.stat().st_nlink != 1:
            raise ValueError("Not a private regular file")
        count += 1
        if count > 2048:
            raise ValueError("Too many files")
        with source.open("rb") as inp:
            while True:
                block = inp.read(65536)
                if not block:
                    break
                size += len(block)
                if size > 256 * 1024 * 1024:
                    raise ValueError("Too large")
                stream.write(block)

    with target.open("xb") as output:
        try:
            os.fchmod(output.fileno(), 0o600)
            if folder:
                with zipfile.ZipFile(output, "w") as archive:
                    for root, dirs, files in os.walk(item, onerror=failed):
                        dirs[:] = [n for n in dirs if not n.startswith(".") and not Path(root, n).is_symlink()]
                        for name in files:
                            source = Path(root, name)
                            if name.startswith(".") or source.is_symlink() or not source.is_file():
                                continue
                            with archive.open(str(source.relative_to(item)), "w") as member:
                                copy(source, member)
                if not count:
                    raise ValueError("Empty folder")
            else:
                copy(item, output)
            output.flush()
        except BaseException:
            if not target.is_symlink() and os.path.samestat(target.stat(), os.fstat(output.fileno())):
                target.unlink()
            raise
    return target


def transfer(tools, choice):
    tr = tools.tr
    if choice == "clipboard":
        return show_qr(tools)
    label = tr("Android 文件 → 容器 → omarchy/root/Public/Omarchy",
               "Android Files → Containers → omarchy/root/Public/Omarchy")
    if choice == "receive":
        if tools.confirm(label, tr("打开 Ubuntu 中转目录", "Open staging folder in Ubuntu")):
            subprocess.Popen(["thunar", str(private_dir("Public/Omarchy"))], env=tools.env, start_new_session=True)
        return
    folder = choice == "folder"
    item = select_file(tr("选择主目录中的可见项目", "Choose a visible item in Home"), folder)
    if item is None:
        return
    confirm = tr("打包可见文件，不含链接 · 仅中转", "ZIP visible files only · No links") if folder else tr(
        "将副本放入中转目录", "Stage a local copy")
    if tools.confirm(tr("不会自动发送 · ", "No automatic sending · ") + item.name, confirm):
        try:
            target = stage_item(item, folder)
        except ValueError:
            return tools.info(tr("仅限主目录可见文件，最多 2048 个、256 MiB", "Visible home files only · 2048 files, 256 MiB max"))
        tools.pick(label, [target.name, tr("请在 Android 文件选择器中手动取用", "Select manually in Android Files")], 565, 220)


if __name__ == "__main__":
    if sys.argv[1:] == ["saver"]:
        actions = runpy.run_path(str(Path(__file__).resolve().with_name("omarchy-menu-actions.py")))
        theme = runpy.run_path(str(Path(__file__).resolve().with_name("omarchy-theme-engine.py")))
        tr = lambda zh, en: en if theme["desktop_language"]() == "en" else zh
        actions["brand"]("system.screensaver", tr, theme)
    elif len(sys.argv) == 3 and sys.argv[1] == "monitor" and sys.argv[2] in ("screensaver", "crash-capture"):
        monitor(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == "remind":
        run_reminder(sys.argv[2])
    elif sys.argv[1:] == ["resume"]:
        resume(dict(os.environ))
    else:
        raise SystemExit("Usage: omarchy-tools.py resume")
