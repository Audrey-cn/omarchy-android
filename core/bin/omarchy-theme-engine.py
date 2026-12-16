#!/usr/bin/env python3
"""
Official Omarchy Wayland Theme Engine & Switcher for Redmi K20 Pro
Runs natively on Wayland (Sway 1.12 / wlroots 0.20.2 + Official Waybar + Wofi/Fuzzel + Swaybg + Mako)
Reads official themes from /root/.local/share/omarchy/themes/<theme>/colors.toml
and optional backgrounds/*, renders a default wallpaper, updates Waybar, Wofi, Fuzzel, Mako,
Alacritty, and Sway, and hot-reloads the live Wayland desktop!
"""
import os
from pathlib import Path
import sys
import glob
import json
import re
import struct
import subprocess
import tempfile
import zlib

OMARCHY_PATH = "/root/.local/share/omarchy"
STATE_DIR = "/root/.local/state/omarchy/current"
DESKTOP_DEFAULTS = "/usr/lib/omarchy-android/desktop/defaults"
WALLPAPER_STORE = "/root/.local/share/omarchy/theme-backgrounds"
THEME_DIR = f"{STATE_DIR}/theme"

def load_bar_inset(path="/root/.config/omarchy/bar-inset"):
    try:
        with open(path, encoding="utf-8") as stream:
            return max(0, min(64, int(stream.read().strip())))
    except (OSError, ValueError):
        return 30

def get_swaysock():
    import sys
    sys.dont_write_bytecode = True
    from omarchy_session import select_sway_socket
    return select_sway_socket(os.environ)

def wl_env():
    return {
        **os.environ,
        "XDG_RUNTIME_DIR": "/tmp",
        "WAYLAND_DISPLAY": os.environ.get("WAYLAND_DISPLAY", "wayland-1"),
        "SWAYSOCK": get_swaysock(),
        "DISPLAY": os.environ.get("DISPLAY", ":0"),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8"
    }

def parse_toml(path):
    res = {}
    if not os.path.exists(path):
        return res
    with open(path, "r") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip()
            if v.startswith('"') and '"' in v[1:]:
                v = v[1:v.index('"', 1)]
            elif v.startswith("'") and "'" in v[1:]:
                v = v[1:v.index("'", 1)]
            else:
                v = v.split("#")[0].strip()
            if v:
                res[k] = v
    return res

def list_themes():
    themes = sorted(os.listdir(f"{OMARCHY_PATH}/themes"))
    return [t for t in themes if os.path.isdir(f"{OMARCHY_PATH}/themes/{t}")]

def read_state(name):
    try:
        with open(f"{STATE_DIR}/{name}", encoding="utf-8") as stream:
            return stream.read().strip()
    except OSError:
        return ""

def saved_selection():
    theme_name = read_state("theme.name")
    if not theme_name or not os.path.isdir(f"{OMARCHY_PATH}/themes/{theme_name}"):
        theme_name = "tokyo-night"
    return theme_name, read_state("background.path") or None

def restore_theme():
    """Restore the user's selection; Tokyo Night is the first-boot default."""
    return apply_theme(*saved_selection())

def wallpapers(theme_name):
    directories = (f"/root/.config/omarchy/backgrounds/{theme_name}",
                   f"{OMARCHY_PATH}/themes/{theme_name}/backgrounds",
                   f"{WALLPAPER_STORE}/{theme_name}",
                   f"{DESKTOP_DEFAULTS}/backgrounds/{theme_name}")
    return [path for directory in directories for path in sorted(glob.glob(f"{directory}/*"))
            if Path(path).is_file() and path.lower().endswith((".webp", ".png", ".jpg", ".jpeg"))]

def default_wallpaper(colors):
    """Render the 15×15 Omarchy mark (upstream icon.png) without a display or downloads."""
    mark = (
        "###############",
        "#......#......#",
        "#.######...##.#",
        "#.#.........#.#",
        "#.#.........#.#",
        "#.#.........#.#",
        "#.#.........#.#",
        "###.........#.#",
        "#.#.........#.#",
        "#.#.........#.#",
        "#.#.........#.#",
        "#.#.........#.#",
        "#.###########.#",
        "#......#......#",
        "########.######",
    )
    # An indexed PNG needs just two palette entries and one unfiltered byte per pixel.
    width, height, scale = 1920, 1080, 12
    side = len(mark) * scale
    margin = bytes((width - side) // 2)
    top = bytes((width + 1) * ((height - side) // 2))
    rows = []
    for line in mark:
        pixels = b"".join((b"\x01" if cell == "#" else b"\x00") * scale for cell in line)
        rows.append((b"\x00" + margin + pixels + margin) * scale)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0)
    data = zlib.compress(top + b"".join(rows) + top)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"PLTE", colors)
            + chunk(b"IDAT", data) + chunk(b"IEND", b""))

def has_wallpaper(path):
    image = Path(path)
    return image.is_file() and image.stat().st_size > 0

def wallpaper_colors(palette):
    def rgb(key, default):
        value = palette.get(key, "")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            value = default
        return bytes.fromhex(value[1:])
    return rgb("background", "#1a1b26") + rgb("accent", "#7aa2f7")

def fetch_theme_wallpapers(theme_name):
    """Start the verified on-demand wallpaper download without delaying the theme switch."""
    fetcher = Path(__file__).resolve().with_name("omarchy-theme-backgrounds")
    if not fetcher.is_file():
        return
    try:
        subprocess.Popen(
            [sys.executable, str(fetcher), "ensure", theme_name, "--reapply"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True, close_fds=True,
        )
    except OSError as exc:
        print(f"Wallpaper download not started: {exc}", file=sys.stderr)

def prepare_wallpaper(theme_name, bg_file, palette):
    """Share the wallpaper cache between full theme restores and desktop updates."""
    state = Path(STATE_DIR)
    state.mkdir(parents=True, exist_ok=True)
    out_png = state / "background.png"
    cached = read_state("background.meta")
    available = has_wallpaper(out_png)
    keep_existing = available and not cached.startswith("generated:")
    if bg_file and Path(bg_file).is_file():
        chosen = bg_file
    elif bg_file and keep_existing and (not cached or cached.startswith(f"{bg_file}:")):
        # Keep an offline selection, but not an unrelated cache from a previous theme.
        return str(out_png)
    else:
        chosen = next(iter(wallpapers(theme_name)), None)

    if chosen:
        try:
            st = Path(chosen).stat()
            signature = f"{chosen}:{st.st_mtime_ns}:{st.st_size}"
            if available and cached == signature:
                return str(out_png)
            with tempfile.TemporaryDirectory(dir=state) as stage:
                tmp_png = f"{stage}/background.png"
                command = (["dwebp", chosen, "-o", tmp_png] if chosen.lower().endswith(".webp")
                           else ["convert", chosen, tmp_png])
                result = subprocess.run(command, check=False, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL)
                if result.returncode == 0 and has_wallpaper(tmp_png):
                    Path(tmp_png).replace(out_png)
                    (state / "background.meta").write_text(signature, encoding="utf-8")
                    (state / "background.path").write_text(chosen, encoding="utf-8")
                    return str(out_png)
        except OSError as exc:
            print(f"Wallpaper unavailable: {exc}", file=sys.stderr)
    if not chosen:
        fetch_theme_wallpapers(theme_name)
    if keep_existing:
        return str(out_png)

    # Do not save the generated image as a user selection. New personal files win.
    colors = wallpaper_colors(palette)
    signature = f"generated:v1:{colors.hex()}"
    if not available or cached != signature:
        with tempfile.TemporaryDirectory(dir=state) as stage:
            tmp_png = Path(stage) / "background.png"
            tmp_png.write_bytes(default_wallpaper(colors))
            tmp_png.replace(out_png)
        (state / "background.meta").write_text(signature, encoding="utf-8")
    return str(out_png)

def render_keybindings(mode, exec_term, exec_apps, exec_menu, exec_keys):
    """Render each active modifier from one complete binding list."""
    bindings = [
        ("Return", f"exec {exec_term}"),
        ("space", f"exec {exec_apps}"),
        ("d", "exec /usr/local/bin/omarchy-dock toggle"),
        ("k", f"exec {exec_keys}"),
        ("w", "kill"), ("q", "kill"), ("j", "layout toggle split"),
        ("t", "floating toggle"), ("f", "fullscreen toggle"),
        ("Tab", "workspace next"), ("Shift+Tab", "workspace prev"),
    ]
    for key, direction in (("Left", "left"), ("Down", "down"), ("Up", "up"), ("Right", "right")):
        bindings.extend(((key, f"focus {direction}"), (f"Shift+{key}", f"move {direction}")))
    for number in range(1, 6):
        bindings.extend(((str(number), f"workspace number {number}"),
                         (f"Shift+{number}", f"move container to workspace number {number}")))
    modifiers = ("$mod", "$alt") if mode == "super+alt" else ("$mod",)
    lines = [f"bindsym {modifier}+{key} {action}" for modifier in modifiers for key, action in bindings]
    menu_key = "$mod+Shift+space" if mode == "alt" else "$mod+$alt+space"
    lines.append(f"bindsym {menu_key} exec {exec_menu}")
    if mode == "super":
        lines.append("bindsym $alt+Tab focus right")
    return "\n".join(lines) + "\n"

def apply_theme(theme_name, bg_file=None):
    tpath = f"{OMARCHY_PATH}/themes/{theme_name}"
    if not os.path.isdir(tpath):
        print(f"Theme {theme_name} not found")
        return False
    os.makedirs(THEME_DIR, exist_ok=True)
    os.makedirs("/root/.config/waybar", exist_ok=True)
    os.makedirs("/root/.config/wofi", exist_ok=True)
    os.makedirs("/root/.config/fuzzel", exist_ok=True)
    os.makedirs("/root/.config/mako", exist_ok=True)
    os.makedirs("/root/.config/sway", exist_ok=True)
    os.makedirs("/root/.config/omarchy/current/theme", exist_ok=True)

    colors = parse_toml(f"{tpath}/colors.toml")
    bg = colors.get("background", "#1a1b26")
    fg = colors.get("foreground", "#a9b1d6")
    cursor = colors.get("cursor", "#c0caf5")
    accent = colors.get("accent", "#7aa2f7")
    sel_bg = colors.get("selection_background", accent)
    sel_fg = colors.get("selection_foreground", cursor)
    c = [colors.get(f"color{i}", fg) for i in range(16)]

    # One published palette is consumed by both the GTK panel and app grid.
    palette = {**colors, "background": bg, "foreground": fg, "accent": accent,
               **{f"color{i}": value for i, value in enumerate(c)}}
    for palette_path in (f"{THEME_DIR}/colors.toml", "/root/.config/omarchy/current/theme/colors.toml"):
        with open(palette_path, "w", encoding="utf-8") as stream:
            for key, value in palette.items():
                stream.write(f"{key} = {json.dumps(value)}\n")

    with open(f"{STATE_DIR}/theme.name", "w") as f:
        f.write(theme_name)

    # 1. Alacritty Theme
    alacritty_theme = f"""[colors.primary]
background = "{bg}"
foreground = "{fg}"

[colors.cursor]
text = "{bg}"
cursor = "{cursor}"

[colors.selection]
text = "{sel_fg}"
background = "{sel_bg}"

[colors.normal]
black   = "{c[0]}"
red     = "{c[1]}"
green   = "{c[2]}"
yellow  = "{c[3]}"
blue    = "{c[4]}"
magenta = "{c[5]}"
cyan    = "{c[6]}"
white   = "{c[7]}"

[colors.bright]
black   = "{c[8]}"
red     = "{c[9]}"
green   = "{c[10]}"
yellow  = "{c[11]}"
blue    = "{c[12]}"
magenta = "{c[13]}"
cyan    = "{c[14]}"
white   = "{c[15]}"
"""
    with open(f"{THEME_DIR}/alacritty.toml", "w") as f:
        f.write(alacritty_theme)
    if os.path.exists("/root/.config/alacritty/alacritty.toml"):
        os.utime("/root/.config/alacritty/alacritty.toml", None)

    # 2. Official Omarchy Waybar Config (1:1 match with official config/omarchy/shell.json)
    waybar_config = {
        "reload_style_on_change": True,
        "layer": "top",
        "position": "top",
        "spacing": 0,
        "height": 28,
        "modules-left": ["custom/omarchy", "sway/workspaces"],
        "modules-center": [
            "custom/ind-dnd",
            "custom/ind-night",
            "custom/ind-awake",
            "custom/ind-sudo",
            "custom/ind-rec",
            "clock",
            "custom/update"
        ],
        "modules-right": [
            "tray",
            "custom/ime",
            "custom/agents",
            "custom/bluetooth",
            "custom/network",
            "custom/audio",
            "custom/monitor",
            "custom/power"
        ],
        "sway/workspaces": {
            "disable-scroll": False,
            "all-outputs": True,
            "format": "{icon}",
            "format-icons": {
                "1": "1", "2": "2", "3": "3", "4": "4", "5": "5",
                "focused": "󱓻",
                "default": ""
            },
            "persistent-workspaces": {"1": [], "2": [], "3": [], "4": [], "5": []}
        },
        "custom/omarchy": {
            "format": "<span font='omarchy'>\ue900</span>",
            "on-click": "/usr/local/bin/omarchy-menu-ui",
            "on-click-right": "alacritty &",
            "tooltip-format": "Omarchy 主菜单 (Alt + M) · 右键打开终端"
        },
        "custom/ind-dnd": {
            "exec": "/usr/local/bin/omarchy-indicator status dnd",
            "return-type": "json",
            "interval": 5,
            "signal": 10,
            "on-click": "/usr/local/bin/omarchy-indicator toggle dnd"
        },
        "custom/ind-night": {
            "exec": "/usr/local/bin/omarchy-indicator status night",
            "return-type": "json",
            "interval": 5,
            "signal": 10,
            "on-click": "/usr/local/bin/omarchy-indicator toggle night"
        },
        "custom/ind-awake": {
            "exec": "/usr/local/bin/omarchy-indicator status awake",
            "return-type": "json",
            "interval": 5,
            "signal": 10,
            "on-click": "/usr/local/bin/omarchy-indicator toggle awake"
        },
        "custom/ind-sudo": {
            "exec": "/usr/local/bin/omarchy-indicator status sudo",
            "return-type": "json",
            "interval": 5,
            "signal": 10,
            "on-click": "/usr/local/bin/omarchy-indicator toggle sudo"
        },
        "custom/ind-rec": {
            "exec": "/usr/local/bin/omarchy-indicator status rec",
            "return-type": "json",
            "interval": 30,
            "signal": 10,
            "on-click": "/usr/local/bin/omarchy-indicator toggle rec"
        },
        "clock": {
            "format": "{:%A %H:%M}",
            "format-alt": "{:%m月%d日 W%V %Y}",
            "tooltip-format": "左键打开日历 · 右键切换格式",
            "on-click": "GDK_BACKEND=wayland /usr/local/bin/omarchy-panel calendar"
        },
        "custom/update": {
            "exec": "/usr/local/bin/omarchy-update-check",
            "return-type": "json",
            "interval": 1800,
            "signal": 11,
            "on-click": "GDK_BACKEND=wayland /usr/local/bin/omarchy-panel update"
        },
        "tray": {
            "icon-size": 15,
            "spacing": 8
        },
        "custom/ime": {
            "exec": "/usr/local/bin/omarchy-ime-status",
            "return-type": "json",
            "interval": 2,
            "signal": 9,
            "on-click": "/usr/local/bin/omarchy-toggle-ime",
            "on-click-right": "DBUS_SESSION_BUS_ADDRESS=unix:path=/tmp/omarchy-dbus.sock fcitx5-configtool &"
        },
        "custom/agents": {
            "format": "󰚩",
            "tooltip": False,
            "on-click": "GDK_BACKEND=wayland /usr/local/bin/omarchy-panel agents"
        },
        "custom/bluetooth": {
            "format": "󰂯",
            "tooltip": False,
            "on-click": "GDK_BACKEND=wayland /usr/local/bin/omarchy-panel bluetooth"
        },
        "custom/network": {
            "exec": "/usr/local/bin/omarchy-net-status",
            "return-type": "json",
            "interval": 5,
            "signal": 7,
            "tooltip": False,
            "on-click": "GDK_BACKEND=wayland /usr/local/bin/omarchy-panel network"
        },
        "custom/audio": {
            "format": "󰕾",
            "tooltip": False,
            "on-click": "GDK_BACKEND=wayland /usr/local/bin/omarchy-panel audio",
            "on-click-right": "pactl set-sink-mute @DEFAULT_SINK@ toggle"
        },
        "custom/monitor": {
            "format": "󰃠",
            "tooltip": False,
            "on-click": "GDK_BACKEND=wayland /usr/local/bin/omarchy-panel monitor"
        },
        "custom/power": {
            "exec": (
                "python3 -c \""
                "import json; cap=None; chg=False\n"
                "try:\n"
                " cap=int(open('/sys/class/power_supply/battery/capacity').read().strip())\n"
                " chg=open('/sys/class/power_supply/battery/status').read().strip().lower() in ('charging','full')\n"
                "except Exception: pass\n"
                "if cap is None:\n"
                " try:\n"
                "  d=json.load(open('/tmp/omarchy-host-status.json'))\n"
                "  v=d.get('battery_level')\n"
                "  cap=int(v) if v is not None else None\n"
                "  chg=bool(d.get('battery_charging'))\n"
                " except Exception: pass\n"
                "if cap is None: print('󰂑 --')\n"
                "else:\n"
                " icons=('󰁺','󰁻','󰁼','󰁽','󰁾','󰁿','󰂀','󰂁','󰂂','󰁹')\n"
                " ic='󰂄' if chg else icons[min(9,max(0,cap//10))]\n"
                " print(f'{ic} {cap}%')\""
            ),
            "interval": 15,
            "tooltip": False,
            "on-click": "GDK_BACKEND=wayland /usr/local/bin/omarchy-panel power"
        }
    }
    with open("/root/.config/waybar/config.jsonc", "w") as f:
        json.dump(waybar_config, f, indent=2, ensure_ascii=False)

    bar_inset = load_bar_inset()

    waybar_css = f"""@define-color background {bg};
@define-color foreground {fg};
@define-color accent {accent};
@define-color muted {c[8]};

* {{
  background-color: @background;
  color: @foreground;
  border: none;
  border-radius: 0;
  min-height: 0;
  font-family: 'JetBrainsMono Nerd Font', 'Noto Sans CJK SC';
  font-size: 12px;
}}

.modules-left {{
  margin-left: {bar_inset}px;
}}

.modules-right {{
  margin-right: {bar_inset}px;
}}

#workspaces button {{
  all: initial;
  padding: 0 6px;
  margin: 0 1.5px;
  min-width: 9px;
  color: @foreground;
  font-family: 'JetBrainsMono Nerd Font';
  font-size: 12px;
}}

#workspaces button.focused {{
  color: @accent;
}}

#workspaces button.empty {{
  opacity: 0.45;
}}

#cpu,
#custom-battery,
#custom-audio,
#custom-network,
#custom-bluetooth,
#custom-agents,
#custom-sudo-toggle,
#custom-update,
#custom-omarchy {{
  min-width: 12px;
  margin: 0 7.5px;
}}

#custom-bluetooth,
#custom-agents {{
  color: @accent;
}}

#custom-update.needs-check {{
  color: alpha(@foreground, 0.45);
}}

#custom-update.has-updates {{
  color: @accent;
}}

#custom-update.interrupted {{
  color: #e0af68;
}}

#clock {{
  padding: 0 12px;
  font-weight: bold;
}}

#custom-ind-dnd, #custom-ind-night, #custom-ind-awake, #custom-ind-sudo, #custom-ind-rec {{
  padding: 0 6px;
  font-size: 13px;
}}

#custom-ind-dnd.inactive, #custom-ind-night.inactive, #custom-ind-awake.inactive, #custom-ind-sudo.inactive, #custom-ind-rec.inactive {{
  opacity: 0.42;
}}

#custom-ind-dnd.active, #custom-ind-night.active, #custom-ind-awake.active {{
  color: @accent;
  opacity: 1.0;
}}

#custom-ind-sudo.active {{
  color: #e0af68;
  opacity: 1.0;
}}

#custom-ime {{
  padding: 0 8px;
  margin: 0 4px;
  font-weight: bold;
}}

#custom-ime.pinyin {{
  color: @accent;
}}

#custom-agents, #custom-bluetooth, #custom-network, #custom-audio, #custom-monitor, #custom-power {{
  padding: 0 8px;
}}

tooltip {{
  padding: 4px 8px;
  border: 1px solid @accent;
}}
"""
    with open("/root/.config/waybar/style.css", "w") as f:
        f.write(waybar_css)

    # 3. Native Wayland Wofi CSS (Matches Official Omarchy Menu.qml dark card + crisp accent bar!)
    wofi_css = f"""window {{
    margin: 0px;
    border: 2px solid {accent};
    border-radius: 8px;
    background-color: {bg};
    font-family: 'JetBrainsMono Nerd Font', 'Noto Sans CJK SC', sans-serif;
    font-size: 13px;
}}

#outer-box {{
    margin: 12px;
    border: none;
    background-color: {bg};
}}

#input {{
    margin: 0px 0px 10px 0px;
    padding: 8px 12px;
    border: 1px solid alpha({accent}, 0.45);
    border-radius: 6px;
    color: {fg};
    background-color: alpha({fg}, 0.06);
    caret-color: {accent};
}}

#input:focus {{
    border: 1px solid {accent};
    color: {fg};
    background-color: alpha({fg}, 0.09);
}}

#inner-box {{
    margin: 0px;
    border: none;
    background-color: {bg};
}}

#scroll {{
    margin: 0px;
    border: none;
}}

#text {{
    margin: 2px 6px;
    border: none;
    color: {fg};
}}

#entry {{
    padding: 7px 10px;
    border-radius: 6px;
    border-left: 3px solid transparent;
    background-color: transparent;
}}

#entry:selected {{
    background-color: alpha({accent}, 0.20);
    border-left: 3px solid {accent};
}}

#entry:selected #text {{
    color: {fg};
    font-weight: bold;
}}
"""
    with open("/root/.config/wofi/style.css", "w") as f:
        f.write(wofi_css)

    # 3b. Native Wayland Wofi 3-Column App Grid CSS
    grid_css = wofi_css.replace("padding: 7px 10px;", "padding: 12px 14px; margin: 4px;")
    with open("/root/.config/wofi/grid.css", "w") as f:
        f.write(grid_css)

    # 4. Native Wayland Mako Notification Config
    mako_cfg = f"""font=JetBrainsMono Nerd Font 11
background-color={bg}
text-color={fg}
border-color={accent}
border-size=2
border-radius=0
padding=12
margin=10
default-timeout=4000
"""
    with open("/root/.config/mako/config", "w") as f:
        f.write(mako_cfg)

    # 5. Update Sway Wayland Compositor Config (Matches Omarchy looknfeel.conf & tiling-v2.conf)
    saved_scale = "1.5"
    try:
        if os.path.exists("/root/.config/omarchy/display-scale"):
            saved_scale = open("/root/.config/omarchy/display-scale").read().strip() or "1.5"
    except Exception:
        pass

    output_line = f"output X11-1 scale {saved_scale}"
    try:
        xr = subprocess.check_output(["xrandr"], env={**os.environ, "DISPLAY": os.environ.get("DISPLAY", ":0")}, text=True, stderr=subprocess.DEVNULL, timeout=2)
        m = re.search(r"current\s+(\d+)\s+x\s+(\d+)", xr)
        if m:
            w, h = int(m.group(1)), int(m.group(2))
            if w >= 300 and h >= 300:
                output_line = f"output X11-1 mode {w}x{h} scale {saved_scale}"
    except Exception:
        pass

    if os.path.exists("/data/adb/ubuntu-chroot.sh"):
        exec_term = "/data/adb/ubuntu-chroot.sh 'WAYLAND_DISPLAY=wayland-1 XDG_RUNTIME_DIR=/tmp alacritty'"
        exec_apps = "/data/adb/ubuntu-chroot.sh '/usr/local/bin/omarchy-menu-ui apps'"
        exec_menu = "/data/adb/ubuntu-chroot.sh '/usr/local/bin/omarchy-menu-ui'"
        exec_keys = "/data/adb/ubuntu-chroot.sh '/usr/local/bin/omarchy-menu-ui keybindings'"
        default_mod_mode = "super"
    else:
        exec_term = "alacritty"
        exec_apps = "/usr/local/bin/omarchy-menu-ui apps"
        exec_menu = "/usr/local/bin/omarchy-menu-ui"
        exec_keys = "/usr/local/bin/omarchy-menu-ui keybindings"
        default_mod_mode = "super+alt"

    mod_mode = default_mod_mode
    try:
        if os.path.exists("/root/.config/omarchy/modifier.json"):
            with open("/root/.config/omarchy/modifier.json", encoding="utf-8") as stream:
                mcfg = json.load(stream)
            if mcfg.get("mode") in ("super", "alt", "super+alt"):
                mod_mode = mcfg["mode"]
    except Exception:
        pass

    primary_mod = "Mod1" if mod_mode == "alt" else "Mod4"
    keybindings = render_keybindings(mod_mode, exec_term, exec_apps, exec_menu, exec_keys)

    sway_cfg = f"""set $mod {primary_mod}
set $alt Mod1

font pango:JetBrainsMono Nerd Font 10
{output_line}

default_border pixel 2
default_floating_border pixel 2
gaps inner 5
gaps outer 10

# class                 border    backgr.   text    indicator child_border
client.focused          {accent}  {c[0]}    {fg}    {c[6]}    {accent}
client.focused_inactive {c[8]}    {bg}      {fg}    {c[8]}    {c[8]}
client.unfocused        {c[8]}    {bg}      {fg}  {c[8]}    {c[8]}
client.urgent           {c[1]}    {c[1]}    {bg}    {c[1]}    {c[1]}

floating_modifier $mod normal

# Official Omarchy Keybindings
{keybindings}"""
    with open("/root/.config/sway/config", "w") as f:
        f.write(sway_cfg)
    with open("/tmp/omarchy-sway.conf", "w") as f:
        f.write(sway_cfg)

    # 6. Wallpaper
    out_png = prepare_wallpaper(theme_name, bg_file, palette)

    env = wl_env()
    # A full reload discards old bindings when changing modifier modes.
    subprocess.run(["swaymsg", "reload"], check=True, env=env,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Restart swaybg detached from any terminal/PTY, overlapping new and old to avoid black flash.
    sys.dont_write_bytecode = True
    import omarchy_session
    matcher = getattr(omarchy_session, "matching_processes", None)
    old_swaybg = set(matcher({"swaybg"}, env)) if matcher else set()
    if has_wallpaper(out_png):
        if not matcher:
            omarchy_session.stop_session_processes({"swaybg"}, env)
        new_proc = subprocess.Popen(
            ["swaybg", "-i", out_png, "-m", "fill"],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
        )
        if old_swaybg:
            import signal, time
            time.sleep(0.25)
            if new_proc.poll() is None:
                for pid in old_swaybg:
                    if pid != new_proc.pid:
                        try:
                            os.kill(pid, signal.SIGTERM)
                        except OSError:
                            pass

    # Restart Official Waybar & reload Mako on Wayland (detached from caller PTY)
    subprocess.run(["/usr/local/bin/omarchy_session.py", "mako", "reload"], env=env, check=False)
    subprocess.Popen(
        ["/usr/local/bin/launch-waybar"],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
    )
    return True


def ensure_bg():
    """Lightweight self-heal: respawn detached swaybg if missing in the current Wayland session."""
    out_png = f"{STATE_DIR}/background.png"
    if not has_wallpaper(out_png):
        theme_name, bg_file = saved_selection()
        palette = parse_toml(f"{OMARCHY_PATH}/themes/{theme_name}/colors.toml")
        out_png = prepare_wallpaper(theme_name, bg_file, palette)
    env = wl_env()
    sys.dont_write_bytecode = True
    from omarchy_session import matching_processes
    if matching_processes({"swaybg"}, env):
        return True
    subprocess.Popen(
        ["swaybg", "-i", out_png, "-m", "fill"],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
    )
    return True

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Available themes:", ", ".join(list_themes()))
        sys.exit(0)
    cmd = sys.argv[1]
    if cmd == "list":
        for t in list_themes():
            print(t)
    elif cmd == "set" and len(sys.argv) >= 3:
        bg = sys.argv[3] if len(sys.argv) >= 4 else None
        sys.exit(0 if apply_theme(sys.argv[2], bg) else 1)
    elif cmd == "restore":
        sys.exit(0 if restore_theme() else 1)
    elif cmd == "ensure-bg":
        sys.exit(0 if ensure_bg() else 1)
    elif cmd == "next-bg":
        tname, cur = saved_selection()
        bgs = wallpapers(tname)
        if bgs:
            idx = (bgs.index(cur) + 1) % len(bgs) if cur in bgs else 0
            apply_theme(tname, bgs[idx])
