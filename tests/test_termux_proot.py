"""Termux installer and launcher smoke tests with an isolated CLI, never ADB."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
FAKE = r'''#!/usr/bin/env python3
import json, os, pathlib, socket, subprocess, sys, time
P = pathlib.Path
tool = P(sys.argv[0]).name
args = sys.argv[1:]
prefix = P(os.environ["PREFIX"])
guest = prefix / "var/lib/proot-distro/containers/omarchy-noble"
with open(prefix / "calls", "a") as log:
    print(json.dumps([tool, *args]), file=log)
if tool == "proot-distro":
    if args[0] == "install":
        assert args[1:] == ["ubuntu:24.04", "--architecture", "aarch64", "--name", "omarchy-noble"]
        if os.environ.get("FAIL") == "install":
            sys.exit(43)
        (guest / "rootfs").mkdir(parents=True)
    else:
        assert args[:2] == ["login", "omarchy-noble"]
        command = args[args.index("--")+1:]
        if command[0] == "/usr/bin/env":
            assert command[1:5] == ["DISPLAY=:0", "XDG_RUNTIME_DIR=/tmp", "WAYLAND_DISPLAY=wayland-5", "SWAYSOCK=/tmp/sway-ipc.1.2.sock"]
            tmp = P(args[args.index("--bind")+1].split(":")[0])
            assert tmp.name.startswith("omarchy.")
            assert (tmp/"first-theme").is_file() == (os.environ.get("CUSTOM") != "1")
            subprocess.run(["bash", "-n", "-c", command[-1]], check=True)
        elif command[0] == "/bin/bash":
            script = command[-1]
            subprocess.run(["bash", "-n", "-c", script], check=True)
            if "/etc/os-release" in script:
                env = dict(os.environ, ID="ubuntu", VERSION_ID=os.environ.get("VERSION", "24.04"),
                           VERSION_CODENAME="noble", ARCH=os.environ.get("ARCH", "arm64"))
                script = script.replace(". /etc/os-release", 'dpkg() { echo "$ARCH"; }')
                sys.exit(subprocess.call(["bash", "-ec", script], env=env))
            if os.environ.get("FAIL") == "apt":
                sys.exit(53)
        else:
            assert command == ["bash", "-s"]
elif tool in ("sway", "termux-x11"):
    if tool == "termux-x11":
        paths = [prefix / "tmp/.X11-unix/X0"]
    else:
        (prefix / "sway-copy").write_bytes(P(args[1]).read_bytes())
        paths = [P(os.environ["XDG_RUNTIME_DIR"]) / name for name in ("wayland-5", "sway-ipc.1.2.sock")]
    sockets = []
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        sock = socket.socket(socket.AF_UNIX)
        sock.bind(str(path))
        sock.listen(1)
        sockets.append(sock)
    time.sleep(20)
elif tool == "pactl" and args[0] == "load-module":
    print(13)
'''


class TermuxProotTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="oa-", dir="/tmp")
        self.addCleanup(temp.cleanup)
        work = Path(temp.name)
        self.prefix = work / "p"
        self.home = work / "home"
        self.tmp = self.prefix / "tmp"
        self.runtime = self.prefix / "var/lib/proot-distro"
        self.guest = self.runtime / "containers/omarchy-noble"
        self.rootfs = self.guest / "rootfs"
        self.launcher = self.home / "start-omarchy-noble.sh"
        self.config = self.rootfs / "root/.config/sway/config"
        self.repo = work / "checkout"
        for path in ["install.sh", "scripts/stage-core.sh", "runtime/install-network-tools.sh"]:
            dst = self.repo / path
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / path, dst)
        for path in ["runtime/proot", "core"]:
            shutil.copytree(REPO / path, self.repo / path)
        self.home.mkdir()
        self.tmp.mkdir(parents=True)
        for name in ["pkg", "flock", "proot-distro", "termux-x11", "am", "pulseaudio",
                     "pactl", "sway", "swaymsg", "pkill"]:
            tool = self.prefix / name
            tool.write_text("#!/bin/sh\nexit 0\n" if name in {"pkg", "flock", "am", "pulseaudio", "swaymsg"} else FAKE)
            tool.chmod(0o755)
        self.env = dict(os.environ, PREFIX=str(self.prefix), TERMUX__PREFIX=str(self.prefix),
                        HOME=str(self.home), PATH=f"{self.prefix}:{os.environ['PATH']}")

    def run_script(self, *args, **env):
        return subprocess.run(["bash", *args], cwd=self.home, text=True, capture_output=True,
                              timeout=12, env={**self.env, **env})

    def install(self, **env):
        return self.run_script(self.repo / "install.sh", "--mode", "proot", **env)

    def calls(self, tool):
        path = self.prefix / "calls"
        calls = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        return [c[1:] for c in calls if c[0] == tool]

    def test_fresh_install_preserves_both_ubuntu_layouts_and_old_shortcut(self):
        old = self.home / "start-omarchy.sh"
        old.write_text("personal")
        roots = [self.runtime / "installed-rootfs/ubuntu", self.runtime / "containers/ubuntu/rootfs"]
        for root in roots:
            root.mkdir(parents=True)
            (root / "personal").write_text("keep")
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(old.read_text(), "personal")
        self.assertTrue(self.launcher.is_file())
        for root in roots:
            self.assertEqual(list(root.iterdir()), [root / "personal"])
        self.assertEqual(self.config.read_bytes(), (REPO / "core/config/sway/config").read_bytes())
        self.assertEqual((self.rootfs / "usr/local/bin/omarchy_session.py").stat().st_mode & 0o777, 0o755)
        self.assertIn("ubuntu:24.04", self.calls("proot-distro")[0])

    def test_failed_install_or_wrong_guest_does_not_stage_or_publish(self):
        for env in [dict(FAIL="install"), dict(VERSION="26.04"), dict(ARCH="amd64")]:
            with self.subTest(env=env):
                result = self.install(**env)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.launcher.exists())
                self.assertFalse(self.config.exists())
                self.assertFalse((self.runtime / "installed-rootfs/ubuntu").exists())
                if self.guest.exists():
                    shutil.rmtree(self.guest)

    def test_package_failure_can_resume_then_upgrade_without_replacing_custom_settings(self):
        self.assertEqual(self.install(FAIL="apt").returncode, 53)
        self.assertFalse(self.launcher.exists())
        self.assertFalse(self.config.exists())
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        profile = self.rootfs / "root/.config/fcitx5/profile"
        self.config.write_text("my bindings")
        profile.write_text("my input")
        source = self.repo / "core/bin/omarchy-menu-ui"
        source.write_text("#!/bin/bash\necho update\n")
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.config.read_text(), "my bindings")
        self.assertEqual(profile.read_text(), "my input")
        self.assertEqual((self.rootfs / "usr/local/bin/omarchy-menu-ui").read_bytes(), source.read_bytes())
        self.assertEqual(sum(c[0] == "install" for c in self.calls("proot-distro")), 1)
        result = self.run_script(self.launcher, CUSTOM="1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.prefix / "sway-copy").read_text(), "my bindings")

    def test_termux_has_an_offline_wallpaper_and_a_verified_download_manifest(self):
        self.assertEqual(self.install().returncode, 0)
        path = self.rootfs / "root/.local/share/omarchy/theme-backgrounds/tokyo-night/0-liftoff.webp"
        self.assertEqual(path.read_bytes(), (REPO / "core/config/backgrounds/tokyo-night/0-liftoff.webp").read_bytes())
        manifest = self.rootfs / "usr/local/config/theme-backgrounds.json"
        self.assertEqual(manifest.read_bytes(), (REPO / "core/config/theme-backgrounds.json").read_bytes())
        self.assertFalse((self.rootfs / "usr/lib/omarchy-android/desktop").exists())
        path.write_bytes(b"custom copy")
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual(path.read_bytes(), b"custom copy")

    def test_symlinked_command_directory_cannot_redirect_an_upgrade(self):
        self.assertEqual(self.install().returncode, 0)
        directory = self.rootfs / "usr/local/bin"
        outside = self.home / "outside"
        outside.mkdir()
        directory.rename(directory.with_name("saved-bin"))
        directory.symlink_to(outside, target_is_directory=True)
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual(list(outside.iterdir()), [])

    def test_unmanaged_container_never_triggers_login_or_migration(self):
        for root in [self.guest, self.runtime / "installed-rootfs/omarchy-noble"]:
            root.mkdir(parents=True)
            self.assertNotEqual(self.install().returncode, 0)
            self.assertEqual(self.calls("proot-distro"), [])
            root.rmdir()

    def test_edited_command_and_launcher_are_not_overwritten(self):
        self.assertEqual(self.install().returncode, 0)
        for path in [self.rootfs / "usr/local/bin/launch-waybar", self.launcher]:
            original = path.read_bytes()
            path.write_text("custom")
            self.assertNotEqual(self.install().returncode, 0)
            self.assertEqual(path.read_text(), "custom")
            path.write_bytes(original)

    def test_launcher_uses_own_sockets_and_routes_hotkeys_to_guest(self):
        self.assertEqual(self.install().returncode, 0)
        unrelated = self.tmp / "wayland-1"
        unrelated.write_text("external")
        result = self.run_script(self.launcher)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--guest /usr/local/bin/omarchy-menu-ui apps", (self.prefix / "sway-copy").read_text())
        self.assertEqual(unrelated.read_text(), "external")
        self.assertFalse(self.calls("pkill"))
        self.assertEqual(self.calls("pactl")[-1], ["unload-module", "13"])
        self.assertNotEqual(self.run_script(self.launcher).returncode, 0)
        self.assertEqual(len(self.calls("termux-x11")), 1)
