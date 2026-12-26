"""Compatibility for automatic Omarchy startup. Never edit the installed guest scripts."""
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

BIN = Path("/usr/local/bin")
HOME = Path("/root")
RUNTIME = Path("/tmp")
FACTORY_SWAY = {
    "e4aa7c5f048879f11c2a5e8fdf05a456b86d952972334e3bc8446b9881436725",  # 6c8d51b
    "67fbc948c8e343d986d659c3fd3cc735d3226ae1ad4de2f74c1478739220bc5e",  # e550303
}
# The two releases of the X11 recovery program have the same restore invocation.
LEGACY_RECOVERY = "adb7d39bce898808c39472d54803ce6dfa66044c5255fd6dbc8c62f43f232dae"
SPLIT_RECOVERY = "11bd270e00f1503ca09754847cfb3a7eda240e903399418ebaa6fd4d746cfcea"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def isolated_bridge(bridge):
    # The initial image always binds 18901. Only admit verified split-port pairs.
    return (digest(bridge) == "bc8ed1cfa9a289860ca322f66bf4eea9e98d6ed16ecedb64dfcce27d2e7eaeef"
            and digest(bridge.resolve().with_name("omarchy_session.py")) ==
            "949ac60d5590682d5b9f6db3b3e751a33b2c243a619e8fc2694fa87e465f8c9a")


def pristine():
    """Only run a legacy generator on its first boot with untouched seed files."""
    config = HOME / ".config"
    state = HOME / ".local/state/omarchy/current"
    sway = config / "sway/config"
    targets = [config / name for name in (
        "waybar/config.jsonc", "waybar/style.css", "wofi/style.css", "wofi/grid.css",
        "mako/config", "omarchy/current/theme/colors.toml")]
    targets += [state / name for name in (
        "theme.name", "theme/colors.toml", "theme/alacritty.toml", "theme-files.json",
        "background.png", "background.meta", "background.path")]
    for path in [sway, *targets]:
        if path.is_symlink() or any(p.is_symlink() for p in path.parents if p.is_relative_to(HOME)):
            return False
        if path.exists() and (path != sway or not sway.is_file() or digest(sway) not in FACTORY_SWAY):
            return False
    return True


def legacy_display():
    """Use Sway's own background process. Never inject a user path into Sway IPC."""
    state = HOME / ".local/state/omarchy/current"
    try:
        bg = state / "background.png"
        if not bg.is_file():
            bg = Path((state / "background.path").read_text().rstrip("\n"))
        if bg.is_absolute() and bg.resolve().is_relative_to(HOME) and bg.is_file():
            sockets = [p for p in RUNTIME.glob("sway-ipc.*.sock") if p.is_socket()]
            if len(sockets) == 1:
                alias = Path(tempfile.mkdtemp(prefix="omarchy-bg-", dir=RUNTIME)) / "image"
                alias.symlink_to(bg)
                subprocess.run(["swaymsg", "-s", str(sockets[0]), "output * bg " + str(alias) + " fill"],
                               check=False, timeout=3)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
        pass  # Wallpaper errors must not suppress the bar.
    bar = HOME / ".config/waybar"
    if (bar / "config.jsonc").is_file() and (bar / "style.css").is_file():
        subprocess.run([BIN / "launch-waybar"], check=True)
    else:
        # Waybar searches user settings first, then /etc/xdg, for each missing file.
        with (RUNTIME / "waybar.log").open("ab") as log:
            subprocess.Popen(["waybar"], stdin=subprocess.DEVNULL, stdout=log,
                             stderr=log, start_new_session=True)


def recover_legacy(script, mode):
    """Keep the installed recovery's session checks, deadline and bridge handling."""
    sys.path.insert(0, str(script.resolve().parent))
    entry = runpy.run_path(str(script))["main"]

    class Commands:
        def __getattr__(self, name):
            return getattr(subprocess, name)

        def run(self, argv, **kwargs):
            if argv == ["/usr/local/bin/omarchy-theme-engine.py", "restore"]:
                argv = [sys.executable, "-B", __file__, mode, "theme"]
            return subprocess.run(argv, **kwargs)

    # Only the two known recovery programs reach here. Scope the adapter to that
    # script, leaving subprocess and the guest's normal theme commands unchanged.
    entry.__globals__["subprocess"] = Commands()
    raise SystemExit(entry())


def main(mode, action):
    acceptance = mode == "acceptance"
    version = os.environ.get("OMARCHY_APK_VERSION_NAME", "")
    if mode not in ("production", "acceptance") or acceptance != version.endswith(".acceptance"):
        raise SystemExit("Unexpected APK identity")
    bridge = BIN / "omarchy-deck-bridge.py"
    if action == "bridge":
        if not acceptance or not isolated_bridge(bridge):
            raise SystemExit("Unverified acceptance bridge")
        os.execl(sys.executable, "python3", "-B", str(bridge))
    engine = BIN / "omarchy-theme-engine.py"
    source = engine.read_bytes()
    protected = b"def publish_configs(" in source and b"theme-files.json" in source
    if action in ("theme", "initial"):
        if protected or pristine():
            args = ["restore"] if protected or action == "theme" else ["set", "tokyo-night"]
            os.execl(engine, str(engine), *args)
        return legacy_display()
    if action == "recover":
        script = BIN / "omarchy-recover-x11"
        revision = digest(script)
        if acceptance and (revision != SPLIT_RECOVERY or not isolated_bridge(bridge)):
            raise SystemExit("Unverified acceptance recovery")
        if protected:
            os.execl(script, str(script))
        if revision in (LEGACY_RECOVERY, SPLIT_RECOVERY):
            recover_legacy(script, mode)
    raise SystemExit("Unknown recovery program, use a cold start")


if __name__ == "__main__":
    main(*sys.argv[1:])
