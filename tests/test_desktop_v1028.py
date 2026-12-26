"""Exercise Ubuntu guest menu actions and installer routing without host writes."""
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from test_download_route_ui import load_panel

BIN = Path(__file__).resolve().parents[1] / "core/bin"
MENU = runpy.run_path(str(BIN / "omarchy-menu-ui"))


class UbuntuMirrorTests(unittest.TestCase):
    def setUp(self):
        self.panel = load_panel()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.sources = Path(folder.name) / "sources.list"

    def test_switch_preserves_source_options_comments_and_other_files(self):
        original = (
            b"# deb http://ports.ubuntu.com/ubuntu-ports noble main\r\n"
            b"  deb [arch=arm64 signed-by=/keyring.gpg] http://ports.ubuntu.com/ubuntu-ports/ noble main # keep\r\n"
            b"deb-src https://private.example/mirror/ubuntu-ports noble-updates universe\r\n"
            b"deb https://packages.mozilla.org/apt mozilla main\r\n"
            b"deb https://example.net/ubuntu-ports-extra noble main"
        )
        self.sources.write_bytes(original)
        parts = self.sources.parent / "sources.list.d"
        parts.mkdir()
        separate = parts / "other.list"
        separate.write_bytes(original)
        self.assertEqual(self.panel.detect_ubuntu_mirror(self.sources), "custom")
        base = b"https://mirrors.tuna.tsinghua.edu.cn/ubuntu-ports"
        self.panel.switch_ubuntu_mirror("tuna", self.sources)
        self.assertEqual(self.panel.detect_ubuntu_mirror(self.sources), "tuna")
        self.assertEqual(self.sources.read_bytes(), original.replace(
            b"http://ports.ubuntu.com/ubuntu-ports/ noble", base + b"/ noble",
        ).replace(b"https://private.example/mirror/ubuntu-ports", base))
        self.assertEqual(separate.read_bytes(), original)
        for mode in ("aliyun", "official"):
            self.panel.switch_ubuntu_mirror(mode, self.sources)
            self.assertEqual(self.panel.detect_ubuntu_mirror(self.sources), mode)

    def test_missing_or_unmatched_sources_report_custom_without_rewriting(self):
        self.assertEqual(self.panel.detect_ubuntu_mirror(self.sources), "custom")
        other = "deb https://example.net/apt stable main\n"
        self.sources.write_text(other)
        self.assertEqual(self.panel.detect_ubuntu_mirror(self.sources), "custom")
        with self.assertRaises(ValueError):
            self.panel.switch_ubuntu_mirror("official", self.sources)
        self.assertEqual(self.sources.read_text(), other)


class GuestMenuTests(unittest.TestCase):
    def run_sshd_start(self, route, *, keys_exist, running=False):
        # A CI runner can have its own sshd. Model only the guest's listener.
        commands = self.menu_commands(route)
        self.assertIn("/run/sshd.pid", commands)
        self.assertIn("/usr/sbin/sshd", commands)
        shell = """
ps() { [[ $* == '-p 12345 -o comm=' ]] && echo sshd; }
mkdir() { printf 'mkdir %s\\n' "$*"; }
ls() { return "$KEY_STATUS"; }
ssh-keygen() { printf 'ssh-keygen %s\\n' "$*"; }
sshd_stub() { echo 'sshd'; }
"""
        with tempfile.TemporaryDirectory() as temp:
            pidfile = Path(temp) / "sshd.pid"
            if running:
                pidfile.write_text("12345\n")
            commands = commands.replace("/run/sshd.pid", shlex.quote(str(pidfile)))
            commands = commands.replace("/usr/sbin/sshd", "sshd_stub")
            result = subprocess.run(
                ["bash", "-c", shell + commands],
                env=dict(os.environ, KEY_STATUS="0" if keys_exist else "1"),
                capture_output=True, text=True, check=True,
            )
        return result.stdout.splitlines()

    def test_sshd_start_prepares_directory_and_keys_before_daemon(self):
        for route in ("setup.security.sshd", "setup.security.ssh.sshd"):
            for keys_exist in (False, True):
                with self.subTest(route=route, keys_exist=keys_exist):
                    output = self.run_sshd_start(route, keys_exist=keys_exist)
                    expected = ["mkdir -p /run/sshd"]
                    if not keys_exist:
                        expected.append("ssh-keygen -A")
                    self.assertEqual(output, expected + ["sshd", "✓ SSHD 正在监听"])

    def test_sshd_start_keeps_existing_listener(self):
        for route in ("setup.security.sshd", "setup.security.ssh.sshd"):
            with self.subTest(route=route):
                output = self.run_sshd_start(route, keys_exist=True, running=True)
                self.assertEqual(output, ["✓ SSHD 正在监听"])

    def test_stop_logins_signals_only_the_listener(self):
        commands = self.menu_commands("setup.security.ssh.stop-logins")
        with tempfile.TemporaryDirectory() as temp:
            pidfile = Path(temp) / "sshd.pid"
            pidfile.write_text("12345\n")
            shell = """
ps() { [[ $* == '-p 12345 -o comm=' ]] && echo sshd; }
kill() { echo "kill $*"; }
"""
            result = subprocess.run(
                ["bash", "-c", shell + commands.replace("/run/sshd.pid", shlex.quote(str(pidfile)))],
                capture_output=True, text=True, check=True,
            )
        self.assertIn("kill -TERM 12345", result.stdout)
        self.assertNotIn("upstream-action", result.stdout)

    def menu_commands(self, route):
        action = MENU["execute_item_action"]
        with patch.dict(action.__globals__, run_in_terminal=lambda title, cmd: commands.append(cmd),
                        software_entries=lambda: {f"remove.ai.desktop.{app}": app
                                                   for app in ("claude", "chatgpt", "cc-switch", "amp")}):
            commands = []
            action(route, {"action": "echo upstream-action"}, "Fixture")
        self.assertEqual(len(commands), 1)
        return commands[0]

    def test_cc_switch_moves_to_desktop_submenu_when_present(self):
        navigate = MENU["navigate_menu"]
        for kind in ("install", "remove"):
            for modern in (False, True):
                for already_present in (False, True):
                    with self.subTest(kind=kind, modern=modern, already_present=already_present):
                        parent = f"{kind}.ai"
                        target = f"{parent}.desktop" if modern else parent
                        menu = {parent: {"label": "AI"}}
                        if modern:
                            menu[target] = {"label": "Desktop"}
                        if already_present:
                            menu[f"{target}.cc-switch"] = {"label": "CC Switch"}
                        selected = []

                        def pick(prompt, rows, *args):
                            if modern and prompt == "AI…":
                                self.assertFalse(any("CC Switch" in row for row in rows))
                                return next(row for row in rows if row.endswith("Desktop"))
                            choices = [row for row in rows if row.endswith("CC Switch")]
                            self.assertEqual(len(choices), 1)
                            return choices[0]

                        with patch.dict(
                            navigate.__globals__,
                            load_menu_data=lambda: (menu, {}),
                            software_entries=lambda: {f"{parent}.desktop.cc-switch": "CC Switch"},
                            wofi_pick=pick,
                            execute_item_action=lambda key, item, label: selected.append(key),
                        ):
                            navigate(parent)
                        self.assertEqual(selected, [f"{target}.cc-switch"])

    def test_desktop_removal_routes_match_existing_app_actions(self):
        for app in ("claude", "chatgpt", "cc-switch", "amp"):
            with self.subTest(app=app):
                legacy = self.menu_commands(f"remove.ai.{app}")
                modern = self.menu_commands(f"remove.ai.desktop.{app}")
                self.assertEqual(modern, legacy)
                self.assertEqual(shlex.split(modern),
                                 ["python3", "/usr/local/bin/omarchy-software.py", "run", f"remove.ai.desktop.{app}"])


class GuestInstallerTests(unittest.TestCase):
    def run_installer(self, key, *, fail_install=False, apt_index=True):
        # Redirect guest filesystem paths and stub only external package actions.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            install_script = (BIN / "omarchy-installer.sh").read_text()
            install_script = install_script.replace('*) detect_local_proxy ;;', '*) : ;;')
            install_script = install_script.replace(
                "\nensure_apt_updated\n\ncase", '\nwrite_launcher() { cat > "$1"; }\nensure_apt_updated\n\ncase',
            )
            for path in ("/root", "/etc", "/usr/local/bin", "/usr/share/keyrings", "/usr/sbin", "/var/lib/apt/lists", "/opt", "/tmp", "/run/lock"):
                install_script = install_script.replace(path, f"$FIXTURE{path}")
            for path in ("etc/apt/sources.list.d", "usr/sbin", "var/lib/apt/lists", "tmp"):
                (root / path).mkdir(parents=True)
            (root / "etc/resolv.conf").write_text("fixture\n")
            (root / "etc/os-release").write_text("VERSION_CODENAME=noble\n")
            if apt_index:
                (root / "var/lib/apt/lists/index").write_text("fixture\n")
            for name in ("omarchy-fix-desktops", "omarchy-install-hermes", "omarchy-launch-webapp"):
                path = root / "usr/local/bin" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(f'#!/bin/sh\necho "{name} $*"\n')
                path.chmod(0o755)
            stubs = """
curl() {
    if [[ $* == *farion1231/cc-switch/releases/latest* ]]; then
        echo https://github.com/farion1231/cc-switch/releases/tag/v3.15.0
    else
        printf 'curl %s\\n' "$*"
        while (( $# )); do
            if [[ $1 == -o ]]; then printf fixture > "$2"; return; fi
            shift
        done
    fi
}
dpkg() { echo arm64; }
dpkg-deb() {
    if [[ $3 == Architecture ]]; then echo arm64; return; fi
    case "$2" in
        */cc-switch_arm64.deb) echo cc-switch ;;
        */chatgpt_arm64.deb) echo chatgpt ;;
        */vscode-arm64.deb) echo code ;;
    esac
}
apt-get() {
    printf 'apt-get %s\\n' "$*"
    if [[ $* == *'install -y'*tailscale* ]]; then
        local status=0
        "$FIXTURE/usr/sbin/policy-rc.d" ssh start || status=$?
        [[ $status == 101 && $FAIL_INSTALL == 0 ]]
    fi
}
git() { mkdir -p "${@: -1}"; }
flock() { :; }
python3() {
    if [[ $* == '-m venv '* ]]; then
        local venv=${@: -1}
        mkdir -p "$venv/bin"
        printf '#!/bin/sh\\nexit 0\\n' > "$venv/bin/pip"
        chmod +x "$venv/bin/pip"
    else
        command python3 "$@"
    fi
}
node() { :; }
npm() { echo "npm $*"; }
update-desktop-database() { :; }
"""
            result = subprocess.run(
                ["bash", "-c", stubs + install_script, "installer", "--adapter", key, "Fixture"],
                input="y\n",
                env=dict(os.environ, FIXTURE=temp, FAIL_INSTALL=str(int(fail_install))),
                capture_output=True, text=True,
            )
            return result, (root / "usr/sbin/policy-rc.d").exists(), {
                path.name: path.read_text()
                for path in (root / "etc/apt/sources.list.d").iterdir()
            }

    def test_installer_routes_legacy_and_desktop_ai_keys_to_adapters(self):
        # The adapter-specific messages and command calls identify each route.
        adapters = {
            "cc-switch": "CC Switch v3.15.0",
            "chatgpt": "chatgpt_arm64.deb",
            "claude": "apt-get install -y --no-install-recommends claude-desktop",
            "hermes": "omarchy-install-hermes",
        }
        for app, expected in adapters.items():
            prefixes = ["install.ai", "install.ai.desktop"]
            for prefix in prefixes:
                key = f"{prefix}.{app}"
                with self.subTest(key=key):
                    result, _, _ = self.run_installer(key)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn(expected, result.stdout)
                    if app in ("cc-switch", "chatgpt", "claude"):
                        self.assertIn("omarchy-fix-desktops", result.stdout)

    def test_desktop_ai_adapters_without_apt_skip_index_refresh(self):
        result, _, _ = self.run_installer("install.ai.desktop.hermes", apt_index=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("apt-get", result.stdout)

    def test_unknown_cli_and_mismatched_desktop_routes_do_not_run_unverified_installers(self):
        for route in ("desktop.doubao-say", "desktop.opencode", "desktop.openclaw", "desktop.lm-studio",
                      "desktop.herdr", "desktop.t3-code", "cli.ollama", "cli.opencode"):
            with self.subTest(route=route):
                result, _, _ = self.run_installer(f"install.ai.{route}", apt_index=False)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("未执行任何安装", result.stderr)
                self.assertNotIn("apt-get", result.stdout)
                self.assertNotIn("curl", result.stdout)
                self.assertNotIn("npm", result.stdout)

    def test_tailscale_menu_configures_signed_repo_and_cleans_policy(self):
        for fail in (False, True):
            with self.subTest(fail_install=fail):
                result, policy_exists, sources = self.run_installer(
                    "install.service.tailscale", fail_install=fail,
                )
                self.assertEqual(result.returncode == 0, not fail, result.stderr)
                self.assertIn("noble.noarmor.gpg", result.stdout)
                self.assertIn("signed-by=", sources["tailscale.list"])
                self.assertIn("https://pkgs.tailscale.com/stable/ubuntu noble main", sources["tailscale.list"])
                self.assertIn("openssh-client openssh-server wayvnc tailscale", result.stdout)
                self.assertFalse(policy_exists)
                self.assertEqual("omarchy-pocket-server --with-tailscale --with-vnc" in result.stdout, not fail)

    def test_theme_route_opens_real_picker_instead_of_only_printing_a_hint(self):
        software = runpy.run_path(str(BIN / "omarchy-software.py"))
        with patch.dict(software["run"].__globals__, noble=lambda: True, adapter=lambda name: True,
                        packages=lambda: ({}, set())), patch("subprocess.run") as invoke:
            software["run"]("install.style.theme")
            self.assertEqual(invoke.call_args.args[0], (BIN / "omarchy-menu-ui", "appearance.theme"))


class WallpaperSelfHealTests(unittest.TestCase):
    @staticmethod
    def _load(name, filename):
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader(name, str(BIN / filename))
        spec = importlib.util.spec_from_loader(name, loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        return module

    def test_theme_engine_ensure_bg_spawns_detached_when_missing(self):
        import sys
        import types
        theme_engine = self._load("theme_engine_v1029", "omarchy-theme-engine.py")
        fake_session = types.SimpleNamespace(matching_processes=lambda names, env: [])
        with tempfile.TemporaryDirectory() as temp:
            bg = Path(temp) / "background.png"
            bg.write_bytes(b"png")
            with (
                patch.dict(sys.modules, {"omarchy_session": fake_session}),
                patch.object(theme_engine, "STATE_DIR", temp),
                patch.object(theme_engine, "wl_env", return_value={"SWAYSOCK": "/tmp/sway.sock", "WAYLAND_DISPLAY": "wayland-1"}),
                patch.object(theme_engine.subprocess, "Popen") as popen,
            ):
                self.assertTrue(theme_engine.ensure_bg())
            popen.assert_called_once()
            args, kwargs = popen.call_args
            self.assertEqual(args[0], ["swaybg", "-i", str(bg), "-m", "fill"])
            self.assertTrue(kwargs["start_new_session"])
            self.assertEqual(kwargs["stdin"], theme_engine.subprocess.DEVNULL)

    def test_deck_bridge_self_heal_watchdog_respawns_missing_swaybg_detached(self):
        import sys
        import types
        bridge = self._load("deck_bridge_v1029", "omarchy-deck-bridge.py")
        with tempfile.TemporaryDirectory() as temp:
            bg = Path(temp) / "background.png"
            bg.write_bytes(b"png")
            with (
                patch.dict(sys.modules, {"omarchy_session": types.SimpleNamespace(matching_processes=lambda names, env: [])}),
                patch.object(bridge, "wl_env", return_value={"SWAYSOCK": "/tmp/sway.sock", "WAYLAND_DISPLAY": "wayland-1"}),
                patch.object(bridge.subprocess, "Popen") as popen,
            ):
                self.assertTrue(bridge._self_heal_wallpaper_once(str(bg)))
            popen.assert_called_once()
            self.assertTrue(popen.call_args.kwargs["start_new_session"])
            with (
                patch.dict(sys.modules, {"omarchy_session": types.SimpleNamespace(matching_processes=lambda names, env: [1234])}),
                patch.object(bridge, "wl_env", return_value={"SWAYSOCK": "/tmp/sway.sock"}),
                patch.object(bridge.subprocess, "Popen") as popen_running,
            ):
                self.assertFalse(bridge._self_heal_wallpaper_once(str(bg)))
            popen_running.assert_not_called()

    def test_deck_bridge_super_shift_and_move_ws_commands(self):
        bridge = self._load("deck_bridge_ws_move", "omarchy-deck-bridge.py")
        calls = []
        with patch.object(bridge, "run_bg", side_effect=calls.append):
            bridge.handle_key({"key": "2", "super": True, "shift": False})
            bridge.handle_key({"key": "2", "super": True, "shift": True})
            bridge.handle_key({"key": "Left", "super": True, "shift": False})
            bridge.handle_key({"key": "Left", "super": True, "shift": True})
            bridge.handle_cmd({"cmd": "move_ws_3"})
        self.assertEqual(
            calls,
            [
                "swaymsg workspace number 2",
                "swaymsg 'move container to workspace number 2; workspace number 2'",
                "swaymsg focus left",
                "swaymsg move left",
                "swaymsg 'move container to workspace number 3; workspace number 3'",
            ],
        )
