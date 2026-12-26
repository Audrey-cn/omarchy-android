"""Compatibility for automatic Omarchy startup. Never edit the installed guest scripts."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tempfile
import time

BIN = Path("/usr/local/bin")
HOME = Path("/root")
RUNTIME = Path("/tmp")
PROC = Path("/proc")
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
        "waybar/config.jsonc", "waybar/config", "waybar/style.css", "wofi/style.css", "wofi/grid.css",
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


def sway_socket():
    def active(path):
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.settimeout(0.2)
                client.connect(str(path))
            return True
        except OSError:
            return False

    selected = os.environ.get("SWAYSOCK")
    if selected and active(selected):
        return selected
    listeners = [str(p) for p in RUNTIME.glob("sway-ipc.*.sock") if active(p)]
    return listeners[0] if len(listeners) == 1 else None


def legacy_bar(target):
    env = dict(os.environ, SWAYSOCK=target)
    bar = HOME / ".config/waybar"
    config, style = bar / "config.jsonc", bar / "style.css"
    if config.is_file() and style.is_file():
        subprocess.run([BIN / "launch-waybar"], env=env, check=True)
        return
    if not config.is_file():
        config = bar / "config"
    if not config.is_file():
        # Ubuntu's sample config polls MPD and host metrics unavailable under PRoot.
        with tempfile.NamedTemporaryFile(mode="w", prefix="omarchy-waybar-", suffix=".jsonc",
                                         dir=RUNTIME, delete=False) as output:
            json.dump({
                "layer": "top", "position": "top", "height": 28,
                "modules-left": ["sway/workspaces"], "modules-center": ["clock"],
                "modules-right": ["sway/mode"],
                "sway/workspaces": {"all-outputs": True, "format": "{name}",
                                    "persistent-workspaces": {str(i): [] for i in range(1, 6)}},
                "clock": {"format": "{:%H:%M}"},
            }, output)
            config = Path(output.name)
    args = ["waybar", "-c", str(config)]
    if style.is_file():
        args.extend(["-s", str(style)])
    with (RUNTIME / "waybar.log").open("ab") as log:
        subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL, stdout=log,
                         stderr=log, start_new_session=True)


def bridge_already_showing(target, image):
    # X11 recovery keeps the original bridge alive. Its watchdog can restore
    # this exact wallpaper between compositor startup and the theme command.
    try:
        match = runpy.run_path(str(BIN / "omarchy_session.py")).get("matching_processes")
        if not match:
            return False
        for pid in match({"swaybg"}, dict(os.environ, SWAYSOCK=target)):
            try:
                argv = (PROC / str(pid) / "cmdline").read_bytes().rstrip(b"\0").split(b"\0")
            except OSError:
                continue
            if argv[1:] == [b"-i", os.fsencode(image), b"-m", b"fill"]:
                return True
    except (OSError, ImportError):
        pass  # Earlier images do not ship the session helper.
    return False


def legacy_display():
    """Use Sway's own background process. Never inject a user path into Sway IPC."""
    target = sway_socket()
    if not target:
        raise SystemExit("No unambiguous live Sway session for legacy desktop")
    state = HOME / ".local/state/omarchy/current"
    try:
        bg = state / "background.png"
        if not bg.is_file():
            bg = Path((state / "background.path").read_text().rstrip("\n"))
        if (bg.is_absolute() and bg.resolve().is_relative_to(HOME) and bg.is_file()
                and not bridge_already_showing(target, bg)):
            alias = Path(tempfile.mkdtemp(prefix="omarchy-bg-", dir=RUNTIME)) / "image"
            alias.symlink_to(bg)
            subprocess.run(["swaymsg", "-s", target, "output * bg " + str(alias) + " fill"],
                           check=False, timeout=3)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
        pass  # Wallpaper errors must not suppress the bar.
    legacy_bar(target)


def ipc(target, query):
    command = ["swaymsg", "-s", target, "-r"]
    if query.startswith("get_"):
        command.append("-t")
    return json.loads(subprocess.check_output(command + [query], timeout=1))


def visible_x11(outputs):
    return any(o.get("active") is True and o.get("name", "").startswith("X11-") for o in outputs)


def empty_workspace_tree(tree, name):
    # An output-less compositor can hide workspaces. Require a real workspace
    # on the temporary output, then check tiling, floating and scratchpad nodes.
    def empty(node):
        return (node.get("type") in {"root", "output", "workspace"}
                and not node.get("floating_nodes")
                and all(empty(child) for child in node["nodes"]))
    return (tree.get("type") == "root" and empty(tree)
            and any(node.get("type") == "output" and node.get("name") == name
                    and any(child.get("type") == "workspace" for child in node["nodes"])
                    for node in tree["nodes"]))


def no_clients(target):
    # Also cover views displaced from their workspaces during output loss.
    probe = subprocess.run(["swaymsg", "-s", target, "-r", "[all] nop"],
                           capture_output=True, timeout=1)
    return probe.returncode == 2 and json.loads(probe.stdout) == [
        {"success": False, "parse_error": False, "error": "No matching node."}]


def temporary_output(target, outputs):
    if (len(outputs) != 1 or outputs[0].get("active") is not True
            or not outputs[0].get("name", "").startswith("HEADLESS-")):
        return None
    info = Path(target).stat()
    return json.dumps([target, info.st_ino, info.st_ctime_ns, outputs[0]["name"], outputs[0].get("id")])


def prepare_display(session, deadline=float("inf")):
    """A dead X11 backend can leave Sway IPC and the Wayland listener alive."""
    previous = session()
    if not previous:
        return
    target = previous[0]
    record = RUNTIME / ".omarchy-recovery-output"
    expected = None
    for _ in range(2):
        outputs = ipc(target, "get_outputs")
        if visible_x11(outputs):
            return
        if outputs != []:
            expected = temporary_output(target, outputs)
            if (not expected or record.is_symlink() or not record.is_file()
                    or record.read_text() != expected):
                raise RuntimeError("Unexpected output, preserving desktop")
            break
        time.sleep(0.2)
    if session() != previous:
        raise RuntimeError("Display changed during recovery")
    # Ask Sway to reattach before considering a restart. On a disconnected
    # backend this can produce HEADLESS-1 instead, exposing hidden windows.
    if not expected:
        response = ipc(target, "create_output")
        if not response or not all(row.get("success") for row in response):
            raise RuntimeError("Cannot inspect disconnected desktop")
    for _ in range(2):
        time.sleep(0.25)
        outputs = ipc(target, "get_outputs")
        if visible_x11(outputs):
            return
        identity = temporary_output(target, outputs)
        if not identity or (expected and expected != identity):
            raise RuntimeError("Unexpected output, preserving desktop")
        if not expected:
            # A later retry must recognize only this output on this socket.
            with tempfile.NamedTemporaryFile(mode="w", dir=RUNTIME, delete=False) as handle:
                handle.write(identity)
            Path(handle.name).replace(record)
            expected = identity
        if not empty_workspace_tree(ipc(target, "get_tree"), outputs[0]["name"]):
            raise RuntimeError("Desktop may contain open windows, preserving session")
    if session() != previous or time.monotonic() + 5 >= deadline or not no_clients(target):
        raise RuntimeError("Cannot confirm safe restart, preserving desktop")
    print("Disconnected X11 backend, restarting empty Sway desktop", flush=True)
    subprocess.run(["swaymsg", "-s", target, "exit"], check=False, timeout=1)
    for _ in range(15):
        time.sleep(0.1)
        if not session():
            record.unlink(missing_ok=True)
            return
    raise RuntimeError("Disconnected Sway did not exit")


def recover_known(script, mode):
    """Run inside the installed recovery's lock, session checks and deadline."""
    sys.path.insert(0, str(script.resolve().parent))
    entry = runpy.run_path(str(script))["main"]
    scope = entry.__globals__
    original = scope["recover"]

    def recover(environment, deadline):
        environment.setdefault("DISPLAY", ":0")
        environment.setdefault("XDG_RUNTIME_DIR", "/tmp")

        def session():
            return scope["session"](environment)

        bus = environment.get("DBUS_SESSION_BUS_ADDRESS", "unix:path=/tmp/omarchy-dbus.sock")
        if not bus.startswith("unix:path=") or not scope["unix_listening"](bus[len("unix:path="):]):
            raise RuntimeError("Guest D-Bus unavailable, preserving desktop")
        prepare_display(session, deadline)
        original(environment, deadline)
        while time.monotonic() < deadline:
            current = session()
            if current and visible_x11(ipc(current[0], "get_outputs")):
                return
            time.sleep(0.2)
        raise RuntimeError("No active X11 output after recovery")

    scope["recover"] = recover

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
        if revision in (LEGACY_RECOVERY, SPLIT_RECOVERY):
            recover_known(script, mode)
        if protected:
            os.execl(script, str(script))
    raise SystemExit("Unknown recovery program, use a cold start")


if __name__ == "__main__":
    main(*sys.argv[1:])
