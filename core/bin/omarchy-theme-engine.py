#!/usr/bin/env python3
"""
Official Omarchy Wayland Theme Engine & Switcher for Redmi K20 Pro
Runs natively on Wayland (Sway 1.12 / wlroots 0.20.2 + Official Waybar + Wofi/Fuzzel + Swaybg + Mako)
Reads official themes from /root/.local/share/omarchy/themes/<theme>/colors.toml
and optional backgrounds/*, renders a default wallpaper, updates Waybar, Wofi, Fuzzel, Mako,
Alacritty, and Sway, and hot-reloads the live Wayland desktop!
"""
import fcntl
from functools import cache
import os
from os.path import islink, lexists
from pathlib import Path
import sys
import glob
import hashlib
import json
import re
import runpy
import shutil
import struct
import subprocess
import tempfile
import zlib

OMARCHY_PATH = "/root/.local/share/omarchy"
STATE_DIR = "/root/.local/state/omarchy/current"
DESKTOP_DEFAULTS = "/usr/lib/omarchy-android/desktop/defaults"
USER_BACKGROUNDS = "/root/.config/omarchy/backgrounds"
WALLPAPER_STORE = "/root/.local/share/omarchy/theme-backgrounds"
THEME_DIR = f"{STATE_DIR}/theme"
CONFIG_DIR = "/root/.config"
RUNTIME_SWAY = "/tmp/omarchy-sway.conf"
ZONEINFO = Path("/usr/share/zoneinfo")
ICON_DIRS = (Path("/usr/share/icons"), Path("/usr/local/share/icons"))
SESSION_BIN = Path("/usr/local/bin")
# The initial media and external Termux installer seed this exact Sway file
# before the first restore, including on installations without a desktop DEB.
FACTORY_SWAY = "e4aa7c5f048879f11c2a5e8fdf05a456b86d952972334e3bc8446b9881436725"

def load_bar_inset(path=None):
    if path is None:
        path = Path(CONFIG_DIR) / "omarchy/bar-inset"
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
    return desktop_env({
        **os.environ,
        "XDG_RUNTIME_DIR": "/tmp",
        "WAYLAND_DISPLAY": os.environ.get("WAYLAND_DISPLAY", "wayland-1"),
        "SWAYSOCK": get_swaysock(),
        "DISPLAY": os.environ.get("DISPLAY", ":0"),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8"
    })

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
    """List selectable stills in source order. Personal files override namesakes."""
    directories = (f"{USER_BACKGROUNDS}/{theme_name}",
                   f"{OMARCHY_PATH}/themes/{theme_name}/backgrounds",
                   f"{WALLPAPER_STORE}/{theme_name}",
                   f"{DESKTOP_DEFAULTS}/backgrounds/{theme_name}")
    images = {}
    for directory in directories:
        for path in sorted(glob.glob(f"{glob.escape(directory)}/*")):
            name = os.path.basename(path)
            if name in images or not name.lower().endswith((".webp", ".png", ".jpg", ".jpeg")):
                continue
            if has_wallpaper(path):
                images[name] = path
    return list(images.values())

def theme_preview(theme_name, selected=None):
    """Preview a theme without downloading anything or changing the selection."""
    if selected:
        if has_wallpaper(selected):
            return selected
        cached = f"{STATE_DIR}/background.png"
        if has_wallpaper(cached) and cache_matches_selection(read_state("background.meta"), selected):
            return cached
    images = wallpapers(theme_name)
    if images:
        return images[0]
    # An upstream screenshot is suitable for a theme card, never as a wallpaper.
    preview = f"{OMARCHY_PATH}/themes/{theme_name}/preview.png"
    return preview if has_wallpaper(preview) else None

def next_wallpaper(theme_name, current):
    images = wallpapers(theme_name)
    if not images:
        return None
    # A downloaded copy may now stand in for an identical bundled filename.
    names = [os.path.basename(image) for image in images]
    name = os.path.basename(current or "")
    index = names.index(name) + 1 if name in names else 0
    return images[index % len(images)]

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
    try:
        return image.is_file() and image.stat().st_size > 0
    except OSError:
        return False

def cache_matches_selection(meta, selected):
    # Old installations may have cached the chosen image before metadata existed.
    return not meta or meta.startswith(f"{selected}:")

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
            env={**os.environ, "OMARCHY_EXPECTED_BACKGROUND": read_state("background.meta")},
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
    if bg_file and has_wallpaper(bg_file):
        chosen = bg_file
    elif bg_file and keep_existing and cache_matches_selection(cached, bg_file):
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

def render_styles(theme_name):
    """Build the theme files without probing outputs or touching the running desktop."""
    tpath = f"{OMARCHY_PATH}/themes/{theme_name}"
    configs = {}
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
    palette_text = "".join(f"{key} = {json.dumps(value)}\n" for key, value in palette.items())
    configs[f"{THEME_DIR}/colors.toml"] = palette_text
    configs[f"{CONFIG_DIR}/omarchy/current/theme/colors.toml"] = palette_text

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
    configs[f"{THEME_DIR}/alacritty.toml"] = alacritty_theme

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
    configs[f"{CONFIG_DIR}/waybar/config.jsonc"] = json.dumps(waybar_config, indent=2, ensure_ascii=False)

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
    configs[f"{CONFIG_DIR}/waybar/style.css"] = waybar_css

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
    configs[f"{CONFIG_DIR}/wofi/style.css"] = wofi_css

    # 3b. Native Wayland Wofi 3-Column App Grid CSS
    grid_css = wofi_css.replace("padding: 7px 10px;", "padding: 12px 14px; margin: 4px;")
    configs[f"{CONFIG_DIR}/wofi/grid.css"] = grid_css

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
    configs[f"{CONFIG_DIR}/mako/config"] = mako_cfg
    return palette, configs


def render_configs(theme_name):
    """Render without touching live files. Old releases had no generation receipt."""
    palette, configs = render_styles(theme_name)
    bg, fg, accent = palette["background"], palette["foreground"], palette["accent"]
    c = [palette[f"color{i}"] for i in range(16)]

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
    configs[f"{CONFIG_DIR}/sway/config"] = sway_cfg
    configs[RUNTIME_SWAY] = sway_cfg
    return palette, configs


def linked_config(path):
    return islink(path) or any(islink(p) for p in path.parents
                               if p.is_relative_to(CONFIG_DIR) or p.is_relative_to(STATE_DIR))


def _probe(command, language="C"):
    try:
        return subprocess.check_output(command, encoding="utf-8", timeout=4, stderr=subprocess.DEVNULL,
                                       env=dict(os.environ, LANG=language, LC_ALL=language, LANGUAGE="")).strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""


@cache
def _installed_fonts():
    # Mono and dual-width CJK fonts both work in a terminal. Keep icon-only
    # families for fallback, not as candidates for body text.
    names = set()
    for spacing in (100, 90):
        data = _probe(["fc-list", "-f", "%{family[0]}\n", f":spacing={spacing}"])
        for family in data.splitlines():
            family = family.strip()
            if (re.fullmatch(r"[\w][\w .+\-]{0,95}", family)
                    and not re.search(r"emoji|signwriting|omarchy|symbols?|icons?|awesome", family, re.I)):
                names.add(family)
    return tuple(sorted(names, key=str.casefold))


def desktop_fonts():
    return list(_installed_fonts())


@cache
def _installed_languages():
    known = {item.lower().replace("-", "") for item in _probe(["locale", "-a"]).splitlines()}
    choices = {}
    for code, locale in (("zh-CN", "zh_CN.UTF-8"), ("en", "en_US.UTF-8"), ("en", "C.UTF-8")):
        if code in choices or locale.lower().replace("-", "") not in known:
            continue
        # A damaged PRoot locale archive can silently fall back to ASCII.
        if _probe(["locale", "charmap"], locale).upper().replace("-", "") == "UTF8":
            choices[code] = locale
    return choices


def desktop_languages():
    return dict(_installed_languages())


def _preference(name):
    path = Path(CONFIG_DIR) / "omarchy" / name
    try:
        if linked_config(path) or not path.is_file():
            return ""
        return path.read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        return ""


def _save_preference(name, value, valid):
    path = Path(CONFIG_DIR) / "omarchy" / name
    if linked_config(path) or (lexists(path) and (path.stat().st_nlink != 1 or not valid(_preference(name)))):
        raise ValueError("已有自定义偏好或链接，原文件已保留")
    if not value:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as stage:
        target = Path(stage) / "preference"
        target.write_text(value, encoding="utf-8")
        target.replace(path)


def desktop_font():
    family = _preference("desktop-font")
    return family if family and family in desktop_fonts() else ""


def _check_font(family):
    if family != "" and family not in desktop_fonts():
        raise ValueError("未找到这个等宽字体，请重新选择")


def save_desktop_font(family):
    _check_font(family)
    # A family may have been uninstalled since it was selected.
    _save_preference("desktop-font", family, lambda old: re.fullmatch(r"[\w][\w .+\-]{0,95}", old))


def desktop_language():
    saved = _preference("desktop-language")
    available = desktop_languages()
    return saved if saved in available else next(iter(available), "zh-CN")


def save_desktop_language(code):
    if code not in desktop_languages():
        raise ValueError("当前系统没有可用的对应 UTF-8 语言环境")
    _save_preference("desktop-language", code, lambda old: old in ("zh-CN", "en"))


def _desktop_region():
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate preferences")
        return result

    try:
        region = json.loads(_preference("desktop-region.json"), object_pairs_hook=unique)
        return region if isinstance(region, dict) else {}
    except ValueError:
        return {}


def desktop_icons():
    theme = _desktop_region().get("icons")
    if not isinstance(theme, str) or not re.fullmatch(r"[\w][\w .+\-]{0,95}", theme):
        return ""
    home = Path(CONFIG_DIR).parent
    for directory in (*ICON_DIRS, home / ".local/share/icons", home / ".icons"):
        if (directory / theme / "index.theme").is_file():
            return theme
    return ""


def valid_timezone(name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_+\-]+(?:/[A-Za-z0-9_+\-]+)*", name):
        return False
    try:
        path = (ZONEINFO / name).resolve(strict=True)
        if path.is_relative_to(ZONEINFO.resolve()) and path.is_file():
            with path.open("rb") as source:
                return source.read(4) == b"TZif"
    except (OSError, RuntimeError):
        pass
    return False


def desktop_env(env):
    """Localize only the child process, preserving session, audio and Android maintenance variables."""
    result = dict(env)
    code = desktop_language()
    installed = desktop_languages()
    locale = installed.get(code)
    if locale:
        result.update(LANG=locale, LC_ALL=locale, LANGUAGE="zh_CN:zh" if code == "zh-CN" else "en_US:en")
    region = _desktop_region()
    formats = region.get("formats")
    if formats in ("zh_CN.UTF-8", "en_US.UTF-8") and formats in installed.values():
        result.pop("LC_ALL", None)
        result.update(LC_MESSAGES=locale, LC_CTYPE=locale, LC_COLLATE=locale)
        for field in ("TIME", "MONETARY", "NUMERIC", "MEASUREMENT", "PAPER", "NAME", "ADDRESS", "TELEPHONE"):
            result["LC_" + field] = formats
    if valid_timezone(region.get("timezone")):
        result["TZ"] = region["timezone"]
    editor = region.get("editor")
    if editor in ("vi", "vim", "nvim", "nano", "micro", "code", "codium", "helix", "hx", "emacs",
                  "cursor", "sublime_text", "subl", "zed", "zeditor", "plain", "mousepad", "gedit",
                  "gnome-text-editor", "omarchy-plain"):
        path = result.get("PATH")
        if editor == "helix" and not shutil.which(editor, path=path):
            editor = "hx"
        if shutil.which(editor, path=path):
            result.update(EDITOR=editor, VISUAL=editor)
    return result


def desktop_css(css, family=None, *, appearance=True):
    """Only transform our in-memory template. Preserve Nerd and CJK fallbacks."""
    if appearance:
        region = _desktop_region()
        corners = region.get("gtk-corners")
        if corners in ("sharp", "rounded"):
            radius = "0" if corners == "sharp" else "12px"
            css = re.sub(r"border-radius:\s*\d+(?:px)?;", f"border-radius: {radius};", css)
        animations = region.get("gtk-animations")
        if isinstance(animations, bool):
            duration = "120ms" if animations else "0ms"
            css += f"\nbutton, #entry, flowboxchild {{ transition: background-color {duration} ease; }}\n"
    family = desktop_font() if family is None else family
    if not family or family == "JetBrainsMono Nerd Font":
        return css
    return re.sub(r"""font-family: (['"])JetBrainsMono Nerd Font\1""",
                  lambda m: f"font-family: '{family}', {m[1]}JetBrainsMono Nerd Font{m[1]}", css)


def menu_css(palette, template, family=None):
    # Mirror the shell's menu palette and type scale at launch. Keep the
    # published 1.0.35/36 template stable so old factory files stay recognizable.
    fg, accent = palette["foreground"], palette["accent"]
    return desktop_css(template + f"""
window {{ border: 2px solid {fg}; border-radius: 0; font-size: 12px; }}
#outer-box {{ margin: 18px; }}
#input {{ font-size: 14px; border-radius: 0; }}
#entry {{ padding: 9px 12px; border-radius: 0; border-left: none; }}
#entry:selected {{ background-color: alpha({fg}, 0.08); border-left: none; }}
#entry:selected #text {{ color: {accent}; font-weight: normal; }}
""", family)


def font_preview(font, runtime="/tmp"):
    _check_font(font)
    palette, defaults = render_styles(saved_selection()[0])
    css = menu_css(palette, defaults[f"{CONFIG_DIR}/wofi/style.css"], font)
    return temporary_panel_file(runtime, "font-preview", ".css", css)


def terminal_argv(args):
    """Give explicit Alacritty options precedence. Never edit a terminal dotfile."""
    argv = ["/usr/bin/alacritty"]
    for arg in args:
        if arg in ("-e", "--command", "--"):
            break
        if arg in ("msg", "migrate", "-o", "--option", "--config-file") or arg.startswith(
                ("--option=", "--config-file=", "-o")):
            return argv + args
    font = desktop_font()
    if font:
        argv.extend(["-o", "font.normal.family=" + json.dumps(font, ensure_ascii=False)])
    return argv + args


def style_fragment(css):
    """Recognize simple global overrides, not a stylesheet with its own layout or imports."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S).strip()
    properties = set()
    while css:
        rule = re.match(r"(?:\*|window(?:#waybar)?)\s*\{([^{}@]*)\}", css)
        if not rule:
            return False
        for item in rule[1].strip().rstrip(";").split(";"):
            key, _, value = item.partition(":")
            key = key.strip()
            if not value.strip() or key not in {
                    "font-size", "font-family", "font-weight", "font-style", "color", "background-color"}:
                return False
            properties.add(key)
        css = css[rule.end():].strip()
    return bool(properties) and not {"color", "background-color"} <= properties


CLOCK_FORMATS = {
    "sunday-24h": "%A %H:%M", "sunday-12h": "%A %I:%M %p",
    "sunday-seconds-24h": "%A %H:%M:%S", "sunday-seconds-12h": "%A %I:%M:%S %p",
    "time-24h": "%H:%M", "time-12h": "%I:%M %p",
    "date-24h": "%a %e %b %H:%M", "date-12h": "%a %e %b %I:%M %p",
    "week": "%e %B W%V %Y", "iso": "%Y-%m-%d %H:%M",
    "stacked-24h": "%H\n—\n%M", "stacked-12h": "%I\n—\n%M\n%p",
    "stacked-date": "%d\n%b\nW%V\n'%y", "stacked-time": "%H\n%M",
}
BAR_BACKGROUNDS = {"clear": "transparent", "glassy": "alpha(@background, 0.72)", "opaque": "@background"}
BAR_SETTINGS = {
    "position": {"top", "bottom", "left", "right"},
    "background": set(BAR_BACKGROUNDS),
    "inset": {str(px) for px in range(65)},
    "clock": {key for key in CLOCK_FORMATS if not key.startswith("stacked-")},
    "vertical-clock": {key for key in CLOCK_FORMATS if key.startswith("stacked-")},
    "battery-percentage": {"on", "off"},
}


def bar_setting(key):
    path = Path(CONFIG_DIR) / "omarchy" / f"bar-{key}"
    if linked_config(path) or not path.is_file():
        return None
    try:
        value = path.read_text(encoding="utf-8").strip()
        return value if value in BAR_SETTINGS[key] else None
    except (OSError, ValueError):
        return None


def waybar_profile():
    """Identify exact factory modules without parsing or normalizing a user's JSONC."""
    folder = Path(CONFIG_DIR) / "waybar"
    bare, config, style = folder / "config", folder / "config.jsonc", folder / "style.css"
    if not style.is_file():
        style = None
    if not config.is_file():
        return bare if bare.is_file() else None, style, None, False
    if linked_config(config):
        return config, style, None, False
    _, defaults = render_styles(saved_selection()[0])
    if config.read_bytes() != defaults[str(config)].encode("utf-8"):
        return config, style, None, False
    if lexists(bare):
        # A previous restore may have created stock JSONC beside a personal config.
        return bare if bare.is_file() else config, style, None, False
    if not style or linked_config(style):
        return config, style, None, False
    css = style.read_text(encoding="utf-8")
    partial = style_fragment(css)
    if not partial and css != defaults[str(style)]:
        # Changing the inset alters the next template. Until the next restore
        # the old generated CSS still matches its exact generation receipt.
        if load_receipt().get(str(style)) != hashlib.sha256(css.encode("utf-8")).hexdigest():
            return config, style, None, False
    return config, style, defaults, partial


def save_bar_setting(key, value):
    """Persist only our own preference, never edit the underlying JSONC or CSS."""
    if value not in BAR_SETTINGS.get(key, ()):
        raise ValueError("不支持这个顶栏选项")
    if waybar_profile()[2] is None:
        raise ValueError("顶栏配置由用户管理，请在 Waybar 配置中调整")
    path = Path(CONFIG_DIR) / "omarchy" / f"bar-{key}"
    if linked_config(path) or (lexists(path) and bar_setting(key) is None):
        raise ValueError("已有自定义顶栏偏好，未覆盖原文件")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as stage:
        target = Path(stage) / "preference"
        target.write_text(value, encoding="utf-8")
        target.replace(path)
    vertical = bar_setting("position") in ("left", "right")
    if key == "clock" and vertical:
        return "切换到上方或下方时生效"
    if key == "vertical-clock" and not vertical:
        return "切换到左侧或右侧时生效"
    return None


def temporary_panel_file(runtime, tool, extension, contents):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=runtime,
                                     prefix=f"omarchy-{tool}-", suffix=extension, delete=False) as out:
        out.write(contents)
        return Path(out.name)


def runtime_waybar(config, style, defaults, partial, runtime):
    base = desktop_css(defaults[str(style)], appearance=False)
    modules = json.loads(defaults[str(config)])
    position = bar_setting("position") or "top"
    modules["position"] = position
    vertical = position in ("left", "right")
    if vertical:
        modules.pop("height", None)
        modules["width"] = 54
        modules["clock"]["format-alt"] = "{:%m\n%d}"
        inset = load_bar_inset()
        base += f"""
.modules-left {{ margin-left: 0; margin-top: {inset}px; }}
.modules-right {{ margin-right: 0; margin-bottom: {inset}px; }}
#clock, #custom-ime, #custom-power {{ padding: 2px 0; margin: 0; }}
"""
    clock = (bar_setting("vertical-clock") or "stacked-time") if vertical else bar_setting("clock")
    if clock:
        modules["clock"]["format"] = "{:" + CLOCK_FORMATS[clock] + "}"
        if "%S" in CLOCK_FORMATS[clock]:
            modules["clock"]["interval"] = 1
    if bar_setting("battery-percentage") == "off":
        # The factory command emits a glyph followed by a space and the percentage.
        modules["custom/power"]["exec"] += " | cut -d ' ' -f 1"
    background = bar_setting("background")
    if background:
        # The parent and all descendants have an opaque background by default.
        base += f"""
window#waybar {{ background-color: {BAR_BACKGROUNDS[background]}; }}
window#waybar * {{ background-color: transparent; }}
"""
    # Optional guest features must never leave a partially modified bar.
    try:
        adapter = Path(__file__).resolve().with_name("omarchy-noble.py")
        if adapter.is_file():
            candidate = json.loads(json.dumps(modules))
            runpy.run_path(str(adapter))["extend_waybar"](candidate, vertical)
            json.dumps(candidate)
            modules = candidate
    except Exception as exc:
        print(f"Using standard Waybar modules: {exc}", file=sys.stderr)
    if modules != json.loads(defaults[str(config)]):
        config = temporary_panel_file(runtime, "waybar", ".jsonc", json.dumps(modules, ensure_ascii=False))
    if partial or vertical or background or style.read_text(encoding="utf-8") != base:
        extra = f'@import url("{style.as_uri()}");\n' if partial else ""
        style = temporary_panel_file(runtime, "waybar", ".css", base + extra)
    return config, style, base if partial else None


def panel_files(tool, runtime="/tmp"):
    """Resolve the user's files first. Layer only a small override on a stock panel."""
    folder = Path(CONFIG_DIR) / tool
    style = folder / "style.css"
    if not style.is_file():
        style = None
    if tool == "waybar":
        try:
            config, style, defaults, partial = waybar_profile()
            if defaults is not None:
                return runtime_waybar(config, style, defaults, partial, runtime)
        except (OSError, ValueError):
            config = folder / "config.jsonc"
            if not config.is_file():
                config = folder / "config"
        return config if config and config.is_file() else None, style, None
    if lexists(folder / "config"):
        # A personal Wofi config may specify its own style path.
        return None, None, None
    try:
        if style and not linked_config(style):
            original = style.read_text(encoding="utf-8")
            partial = style_fragment(original)
            palette, defaults = render_styles(saved_selection()[0])
            template = defaults[str(style)]
            if partial or original == template:
                base = menu_css(palette, template)
                extra = f'@import url("{style.as_uri()}");\n' if partial else ""
                return None, temporary_panel_file(runtime, "wofi", ".css", base + extra), base
    except (OSError, ValueError):
        pass
    return None, style, None


def load_receipt():
    try:
        hashes = json.loads((Path(STATE_DIR) / "theme-files.json").read_text(encoding="utf-8"))
        return hashes if isinstance(hashes, dict) else {}
    except (OSError, ValueError):
        return {}


def publish_configs(configs, previous):
    """Adopt exact factory output only. Leave unknown and edited files alone."""
    receipt = Path(STATE_DIR) / "theme-files.json"
    hashes = load_receipt()
    for name, text in configs.items():
        path = Path(name)
        # A user's dotfiles may be links into a separate checkout. Do not
        # follow those links or even create directories inside them.
        if linked_config(path):
            continue
        # Never shadow an existing extensionless Waybar config, or introduce
        # a style override into a directory already managed by a user config.
        if path.parent.name in {"wofi", "waybar"} and lexists(path.parent / "config"):
            continue
        data = text.encode("utf-8")
        expected = hashlib.sha256(data).hexdigest()
        try:
            with open(name, "rb") as current:
                old = current.read()
                target = Path(current.name)
        except FileNotFoundError:
            os.makedirs(str(path.parent), exist_ok=True)
            with open(name, "xb") as new:
                new.write(data)
        else:
            if old != data:
                actual = hashlib.sha256(old).hexdigest()
                factory = name == f"{CONFIG_DIR}/sway/config" and actual == FACTORY_SWAY
                if (not factory and hashes.get(name) != actual
                        and old != previous[name].encode("utf-8")):
                    print(f"Preserved local configuration: {name}", file=sys.stderr)
                    continue
                mode = target.stat().st_mode & 0o777
                with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as out:
                    tmp = Path(out.name)
                    try:
                        out.write(data)
                        out.close()
                        tmp.chmod(mode)
                        if target.is_symlink() or target.read_bytes() != old:
                            print(f"Preserved concurrent edit: {name}", file=sys.stderr)
                            continue
                        tmp.replace(target)
                    finally:
                        tmp.unlink(missing_ok=True)
        hashes[name] = expected
    with tempfile.TemporaryDirectory(dir=STATE_DIR) as stage:
        staged = Path(stage) / "theme-files.json"
        staged.write_text(json.dumps(hashes, sort_keys=True), encoding="utf-8")
        staged.replace(receipt)


def restore_session_apps(env):
    """Called only after Sway accepted a reload. Never block on a persistent Dock."""
    if not env.get("SWAYSOCK"):
        return
    for name, action in (("omarchy-menu-actions.py", "restore"), ("omarchy-dock", "start"),
                         ("omarchy-tools.py", "resume")):
        command = SESSION_BIN / name
        if not command.is_file() or not os.access(command, os.X_OK):
            continue
        try:
            subprocess.Popen([str(command), action], env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError as exc:
            print(f"Could not start {name}: {exc}", file=sys.stderr)


def apply_theme(theme_name, bg_file=None):
    if not os.path.isdir(f"{OMARCHY_PATH}/themes/{theme_name}"):
        print(f"Theme {theme_name} not found")
        return False
    os.makedirs(STATE_DIR, exist_ok=True)
    palette, configs = render_configs(theme_name)
    old_theme, _ = saved_selection()
    previous = configs if old_theme == theme_name else render_configs(old_theme)[1]
    publish_configs(configs, previous)
    with open(f"{STATE_DIR}/theme.name", "w") as f:
        f.write(theme_name)
    terminal = f"{CONFIG_DIR}/alacritty/alacritty.toml"
    if os.path.exists(terminal) and not islink(terminal):
        os.utime(terminal, None)

    # 6. Wallpaper
    out_png = prepare_wallpaper(theme_name, bg_file, palette)

    env = wl_env()
    # A full reload discards old bindings when changing modifier modes.
    subprocess.run(["swaymsg", "reload"], check=True, env=env,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    restore_session_apps(env)

    show_wallpaper(out_png, env)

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


def show_wallpaper(out_png, env):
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

def refresh_downloaded_wallpaper(theme_name):
    """A late download may replace our placeholder, never a newer selection."""
    meta = read_state("background.meta")
    if (read_state("theme.name") != theme_name or
            (not meta.startswith("generated:") and meta != os.environ.get("OMARCHY_EXPECTED_BACKGROUND"))):
        return True
    available = wallpapers(theme_name)
    if not available:
        return False
    palette = parse_toml(f"{OMARCHY_PATH}/themes/{theme_name}/colors.toml")
    image = prepare_wallpaper(theme_name, available[0], palette)
    show_wallpaper(image, wl_env())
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
    if cmd == "terminal":
        argv = terminal_argv(sys.argv[2:])
        os.execve(argv[0], argv, desktop_env(os.environ))
    if cmd in {"set", "restore", "ensure-bg", "next-bg"}:
        # An asynchronous download can finish while a new selection is being
        # rendered. Serialize command-line writers through the end of activation.
        os.makedirs(STATE_DIR, exist_ok=True)
        lock = open(f"{STATE_DIR}/theme.lock", "a")
        fcntl.flock(lock, fcntl.LOCK_EX)
    if cmd == "list":
        for t in list_themes():
            print(t)
    elif cmd == "set" and len(sys.argv) >= 3:
        if os.environ.get("OMARCHY_WALLPAPER_REFRESH") == "1":
            sys.exit(0 if refresh_downloaded_wallpaper(sys.argv[2]) else 1)
        bg = sys.argv[3] if len(sys.argv) >= 4 else None
        sys.exit(0 if apply_theme(sys.argv[2], bg) else 1)
    elif cmd == "restore":
        sys.exit(0 if restore_theme() else 1)
    elif cmd == "ensure-bg":
        sys.exit(0 if ensure_bg() else 1)
    elif cmd == "next-bg":
        tname, cur = saved_selection()
        bg = next_wallpaper(tname, cur)
        if bg:
            apply_theme(tname, bg)
