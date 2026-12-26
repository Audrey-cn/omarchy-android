#!/usr/bin/env python3
"""
Omarchy Deck Bridge (Linux-side receiver for OmarchyDeck.apk)
Listens on TCP 127.0.0.1:18901 (18902 for isolated acceptance builds) for newline-delimited JSON commands:
  - {"type": "key", "key": "...", "super": bool, "ctrl": bool, "alt": bool, "shift": bool}
  - {"type": "text", "text": "中文/英文语音识别文本"} -> Copies to Wayland clipboard & pastes into focused window
  - {"type": "cmd", "cmd": "apps|menu|terminal|kill|fullscreen|ime|phone_toggle|scale_<preset>"}
Works in BOTH Root (chroot) and Non-Root (proot) modes.
"""
import os
import glob
import json
import time
import socket
import subprocess
import tempfile
import threading

STATE_FILE = "/root/.local/state/omarchy/deck-orientation"
QUEUE_DIR = "/tmp/omarchy-browser-queue"
# JSON numeric scalar plus the two-decimal text consumed by the panel/theme engine.
SCALE_JSON_FILE = "/root/.config/omarchy/display_scale.json"
SCALE_FILE = "/root/.config/omarchy/display-scale"


def get_swaysock():
    import sys
    sys.dont_write_bytecode = True
    from omarchy_session import select_sway_socket
    return select_sway_socket(os.environ)


def wl_env():
    return {
        **os.environ,
        "SHELL": "/bin/bash",
        "HOME": "/root",
        "USER": "root",
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "XDG_RUNTIME_DIR": "/tmp",
        "WAYLAND_DISPLAY": "wayland-1",
        "SWAYSOCK": get_swaysock(),
        "DISPLAY": ":0",
        "PULSE_SERVER": os.environ.get("PULSE_SERVER", "unix:/tmp/pulse/native"),
        "DBUS_SESSION_BUS_ADDRESS": "unix:path=/tmp/omarchy-dbus.sock",
    }


def run_bg(cmd):
    subprocess.Popen(
        cmd, shell=True, env=wl_env(),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def focused_window_info():
    try:
        out = subprocess.check_output(["swaymsg", "-t", "get_tree"], env=wl_env(), text=True, stderr=subprocess.DEVNULL)
        tree = json.loads(out)
        stack = [tree]
        while stack:
            node = stack.pop()
            if node.get("focused"):
                app = (node.get("app_id") or node.get("window_properties", {}).get("class") or "").lower()
                return app, node.get("pid")
            stack.extend(node.get("nodes", []))
            stack.extend(node.get("floating_nodes", []))
    except Exception:
        pass
    return "", None


def focused_app_id():
    return focused_window_info()[0]


def process_uses_webkit(pid):
    if not pid:
        return False
    try:
        with open(f"/proc/{int(pid)}/maps", "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                if "libwebkit" in line:
                    return True
    except (OSError, ValueError):
        pass
    return False


def is_direct_type_app(app, pid=None):
    return (
        any(t in app for t in ("cc-switch", "cc_switch", "ccswitch", "cc switch", "webkit", "tauri"))
        or process_uses_webkit(pid)
    )


def type_text_direct(text, env):
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    args = ["wtype"]
    for idx, line in enumerate(lines):
        if line:
            args += ["--", line]
        if idx < len(lines) - 1:
            args += ["-k", "Return"]
    if len(args) > 1:
        subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def handle_text(msg):
    text = msg.get("text", "")
    if not text:
        return
    env = wl_env()
    # Set Wayland clipboard synchronously and verify wl-paste matches before Ctrl+V (ZERO 1-step lag!)
    subprocess.Popen(["wl-copy", "--", text], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    app, pid = focused_window_info()
    if is_direct_type_app(app, pid):
        type_text_direct(text, env)
        return
    deadline = time.time() + 0.5
    while time.time() < deadline:
        try:
            cur = subprocess.check_output(["wl-paste", "--no-newline"], env=env, text=True, stderr=subprocess.DEVNULL, timeout=0.3)
            if cur == text:
                break
        except Exception:
            pass
        time.sleep(0.03)

    is_term = any(t in app for t in ("alacritty", "kitty", "foot", "terminal", "wezterm"))
    if is_term:
        args = ["wtype", "-M", "ctrl", "-M", "shift", "-k", "v", "-m", "shift", "-m", "ctrl"]
    else:
        args = ["wtype", "-M", "ctrl", "-k", "v", "-m", "ctrl"]
    subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def handle_clipboard_sync(msg):
    text = msg.get("text", "")
    if not text:
        return
    subprocess.Popen(["wl-copy", "--", text], env=wl_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def handle_clipboard_get(conn):
    text = ""
    try:
        text = subprocess.check_output(
            ["wl-paste", "--no-newline"], env=wl_env(), text=True, stderr=subprocess.DEVNULL, timeout=0.6
        )
    except Exception:
        text = ""
    try:
        conn.sendall((json.dumps({"text": text}) + "\n").encode("utf-8"))
    except Exception:
        pass


SUPER_ACTIONS = {
    "space": "/usr/local/bin/omarchy-menu-ui apps",
    "d": "/usr/local/bin/omarchy-dock toggle",
    "m": "/usr/local/bin/omarchy-menu-ui",
    "k": "/usr/local/bin/omarchy-menu-ui keybindings",
    "Escape": "/usr/local/bin/omarchy-menu-ui system",
    "Return": "alacritty",
    "w": "swaymsg kill",
    "q": "swaymsg kill",
    "j": "swaymsg layout toggle split",
    "f": "swaymsg fullscreen toggle",
    "t": "swaymsg floating toggle",
    "i": "/usr/local/bin/omarchy-toggle-ime",
    "Tab": "swaymsg workspace next",
}


def deck_shortcut(code, held):
    """Only exact chords are desktop actions. Leave other bindings to Sway."""
    if held == ["logo", "alt"] and code == "space":
        return SUPER_ACTIONS["m"]
    if held not in (["logo"], ["logo", "shift"]):
        return None
    shift = "shift" in held
    if code in ("1", "2", "3", "4", "5"):
        if shift:
            return f"swaymsg 'move container to workspace number {code}; workspace number {code}'"
        return f"swaymsg workspace number {code}"
    if code in ("Left", "Right", "Up", "Down"):
        return f"swaymsg {'move' if shift else 'focus'} {code.lower()}"
    if shift:
        return "swaymsg workspace prev" if code == "Tab" else None
    return SUPER_ACTIONS.get(code)


def handle_key(msg):
    code = msg.get("key")
    if not isinstance(code, str) or not code or "\0" in code:
        return
    held = []
    for name in ("super", "ctrl", "alt", "shift"):
        value = msg.get(name, False)
        if not isinstance(value, bool):
            return
        if value:
            # wtype calls the Super modifier "logo".
            held.append("logo" if name == "super" else name)
    command = deck_shortcut(code, held)
    if command:
        run_bg(command)
        return

    args = ["wtype"]
    for modifier in held:
        args += ["-M", modifier]
    args += ["-k", code]
    for modifier in reversed(held):
        args += ["-m", modifier]
    subprocess.Popen(args, env=wl_env(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def toggle_phone_orientation():
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    os.makedirs(QUEUE_DIR, exist_ok=True)
    cur = "landscape"
    if os.path.exists(STATE_FILE):
        cur = open(STATE_FILE).read().strip() or "landscape"
    nxt = "portrait" if cur == "landscape" else "landscape"
    open(STATE_FILE, "w").write(nxt)
    act = "rotate_portrait" if nxt == "portrait" else "rotate_landscape"
    with open(f"{QUEUE_DIR}/rot_{int(time.time()*1000)}.json", "w") as f:
        json.dump({"action": act}, f)
    time.sleep(0.8)
    scale = "1.35" if nxt == "portrait" else (open("/root/.config/omarchy/display-scale").read().strip() if os.path.exists("/root/.config/omarchy/display-scale") else "1.25")
    run_bg(f"swaymsg 'output X11-1 scale {scale}'")


def apply_scale(scale):
    subprocess.run(
        ["swaymsg", "output", "X11-1", "scale", scale], env=wl_env(),
        check=True, timeout=3, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    saved = f"{float(scale):.2f}"
    for path in (SCALE_JSON_FILE, SCALE_FILE):
        directory = os.path.dirname(path)
        os.makedirs(directory, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".display-scale-", dir=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(saved)
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


def handle_cmd(msg):
    action = msg.get("cmd", "")
    if action == "copy":
        app = focused_app_id()
        is_term = any(t in app for t in ("alacritty", "kitty", "foot", "terminal", "wezterm"))
        args = (
            ["wtype", "-M", "ctrl", "-M", "shift", "-k", "c", "-m", "shift", "-m", "ctrl"]
            if is_term
            else ["wtype", "-M", "ctrl", "-k", "c", "-m", "ctrl"]
        )
        subprocess.Popen(args, env=wl_env(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    if action == "paste":
        env = wl_env()
        app, pid = focused_window_info()
        if is_direct_type_app(app, pid):
            try:
                clip = subprocess.check_output(
                    ["wl-paste", "--no-newline"], env=env, text=True, stderr=subprocess.DEVNULL, timeout=0.6
                )
            except Exception:
                clip = ""
            if clip:
                type_text_direct(clip, env)
            return
        is_term = any(t in app for t in ("alacritty", "kitty", "foot", "terminal", "wezterm"))
        args = (
            ["wtype", "-M", "ctrl", "-M", "shift", "-k", "v", "-m", "shift", "-m", "ctrl"]
            if is_term
            else ["wtype", "-M", "ctrl", "-k", "v", "-m", "ctrl"]
        )
        subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    if action == "phone_toggle":
        toggle_phone_orientation()
        return
    if action == "toggle_android_ime":
        os.makedirs(QUEUE_DIR, exist_ok=True)
        with open(f"{QUEUE_DIR}/ime_{int(time.time()*1000)}.json", "w") as f:
            json.dump({"action": "toggle_android_ime"}, f)
        return
    if action.startswith("scale_"):
        scale = action.split("_", 1)[1]
        if scale in {"0.85", "1.0", "1.25", "1.5", "1.75", "2.0"}:
            apply_scale(scale)
        return
    if action.startswith("ws_"):
        ws = action.split("_", 1)[1]
        if ws in ("1", "2", "3", "4", "5"):
            run_bg(f"swaymsg workspace number {ws}")
        return
    if action.startswith("move_ws_"):
        ws = action.split("_", 2)[2]
        if ws in ("1", "2", "3", "4", "5"):
            run_bg(f"swaymsg 'move container to workspace number {ws}; workspace number {ws}'")
        return
    mapping = {
        "apps": "/usr/local/bin/omarchy-menu-ui apps",
        "menu": "/usr/local/bin/omarchy-menu-ui",
        "keybindings": "/usr/local/bin/omarchy-menu-ui keybindings",
        "terminal": "alacritty",
        "kill": "swaymsg kill",
        "fullscreen": "swaymsg fullscreen toggle",
        "floating": "swaymsg floating toggle",
        "updates": "/usr/local/bin/omarchy-menu-ui update",
        "ime": "/usr/local/bin/omarchy-toggle-ime",
    }
    if action in mapping:
        run_bg(mapping[action])


def handle_resize(msg):
    w = int(msg.get("w", 0))
    h = int(msg.get("h", 0))
    if w < 300 or h < 300:
        return
    saved_scale = "1.5"
    try:
        if os.path.exists("/root/.config/omarchy/display-scale"):
            saved_scale = open("/root/.config/omarchy/display-scale").read().strip() or "1.5"
    except Exception:
        pass
    run_bg(f"swaymsg 'output X11-1 mode {w}x{h} scale {saved_scale}'")


def _self_heal_wallpaper_once(bg_path="/root/.local/state/omarchy/current/background.png"):
    """Silently respawn swaybg if sway is active and swaybg disappeared (e.g. after APT/terminal exit)."""
    if not os.path.exists(bg_path):
        return False
    env = wl_env()
    if not env.get("SWAYSOCK"):
        return False
    import sys
    sys.dont_write_bytecode = True
    from omarchy_session import matching_processes
    if matching_processes({"swaybg"}, env):
        return False
    subprocess.Popen(
        ["swaybg", "-i", bg_path, "-m", "fill"],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
    )
    return True


def _self_heal_watchdog(interval=15.0):
    while True:
        time.sleep(interval)
        try:
            _self_heal_wallpaper_once()
        except Exception:
            pass


def cmd_server():
    # Recovery checks every file in the managed directory, including bytecode.
    import sys
    sys.dont_write_bytecode = True
    from omarchy_session import deck_port
    port = deck_port()
    threading.Thread(target=_self_heal_watchdog, daemon=True).start()
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", port))
    srv.listen(16)
    print(f"[OmarchyDeckBridge] Listening on 127.0.0.1:{port}", flush=True)

    while True:
        conn, _ = srv.accept()
        try:
            buf = b""
            while True:
                chunk = conn.recv(8192)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    try:
                        msg = json.loads(line.decode("utf-8"))
                        t = msg.get("type")
                        if t == "key":
                            handle_key(msg)
                        elif t == "text":
                            handle_text(msg)
                        elif t == "clipboard_sync":
                            handle_clipboard_sync(msg)
                        elif t == "clipboard_get":
                            handle_clipboard_get(conn)
                        elif t == "cmd":
                            handle_cmd(msg)
                        elif t == "resize":
                            handle_resize(msg)
                    except Exception:
                        pass
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except Exception:
                pass


if __name__ == "__main__":
    cmd_server()
