"""Exercise the Termux launcher without opening ports or holding a wake lock."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "scripts/home-server-mode.sh"
POCKET_SERVER = ROOT / "core/bin/omarchy-pocket-server"


class HomeServerModeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.bin = Path(temporary.name)
        self.env = dict(os.environ, PATH=f"{self.bin}:/usr/bin:/bin", HOME=temporary.name)
        self.env.pop("TAILSCALE_IP", None)
        self.stub("hostname", "echo pocket")
        self.stub("id", "echo u0_a123")
        self.stub("tailscale", "echo 100.90.80.70")
        self.stub("ip", 'echo "2: wlan0 inet 192.168.1.23/24 brd 192.168.1.255 scope global wlan0"')
        self.stub("ifconfig", "exit 1")
        self.stub("getprop", "exit 1")
        for service in ("sshd", "termux-wake-lock", "Xvnc"):
            self.stub(service, f'echo {service} >> "$HOME/service-calls"; exit 1')

    def stub(self, name, body):
        path = self.bin / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def launch(self, *args, check=True, launcher=LAUNCHER):
        return subprocess.run(
            ["bash", launcher, *args], env=self.env, text=True,
            capture_output=True, timeout=5, check=check,
        )

    def test_syntax_and_once(self):
        self.assertTrue(os.access(LAUNCHER, os.X_OK))
        subprocess.run(["bash", "-n", LAUNCHER], check=True, timeout=5)
        output = self.launch("--once", "--with-vnc", "--ssh-port", "2200", "--vnc-port", "5902").stdout
        for expected in ("pocket", "192.168.1.23", "100.90.80.70", "ssh -p 2200 u0_a123@100.90.80.70",
                         "127.0.0.1:5902", "RAM", "Uptime", "Ctrl+C"):
            self.assertIn(expected, output)
        self.assertNotIn("\x1b", output)
        self.assertFalse((self.bin / "service-calls").exists())

    def test_check_falls_back_to_vpn_interface(self):
        self.stub("tailscale", "echo 100.200.1.2")
        self.stub("ip", "exit 1")
        self.stub("ifconfig", 'case "$1" in tun0) echo "inet addr:100.101.2.3 Mask:255.255.255.255";; esac')
        self.assertIn("100.101.2.3", self.launch("--check").stdout)
        self.assertFalse((self.bin / "service-calls").exists())

    def test_android_app_address_can_be_supplied_manually(self):
        self.env["TAILSCALE_IP"] = "100.115.4.5"
        self.assertIn("u0_a123@100.115.4.5", self.launch("--once").stdout)
        self.env["TAILSCALE_IP"] = "100.115.4.256"
        self.assertEqual(self.launch("--once", check=False).returncode, 2)

    def test_dry_run_validates_ports(self):
        self.assertIn("127.0.0.1:5901", self.launch("--dry-run", "--with-vnc").stdout)
        for args in (("--ssh-port",), ("--ssh-port", "65536"), ("--ssh-port", "0"),
                     ("--with-vnc", "--vnc-port", "8022")):
            with self.subTest(args=args):
                self.assertEqual(self.launch("--dry-run", *args, check=False).returncode, 2)
        self.assertFalse((self.bin / "service-calls").exists())

    def test_dry_run_with_tailscale_shows_login_without_starting_services(self):
        self.env.pop("PREFIX", None)
        self.stub("tailscaled", 'echo tailscaled >> "$HOME/service-calls"; exit 1')
        self.stub("mkdir", 'echo mkdir >> "$HOME/service-calls"; exit 1')
        self.stub("tailscale", 'case "$*" in *"ip -4") exit 1;; *) echo tailscale >> "$HOME/service-calls";; esac')
        output = self.launch("--dry-run", "--with-tailscale").stdout
        self.assertIn("userspace-networking", output)
        self.assertIn("tailscale --socket=/run/tailscale/tailscaled.sock up --ssh", output)
        self.assertIn("https://login.tailscale.com/a/", output)
        self.assertNotIn("-p 8022", output)
        self.assertFalse((self.bin / "service-calls").exists())


    def test_builtin_guest_launcher_has_read_only_tailscale_and_vnc_dry_run(self):
        self.assertTrue(POCKET_SERVER.is_file())
        self.assertFalse(POCKET_SERVER.is_symlink())
        self.assertTrue(os.access(POCKET_SERVER, os.X_OK))
        for service in ("wayvnc", "tailscaled", "mkdir"):
            self.stub(service, f'echo {service} >> "$HOME/service-calls"; exit 1')
        args = ("--dry-run", "--with-tailscale", "--with-vnc")
        output = self.launch(*args, launcher=POCKET_SERVER).stdout
        for expected in ("127.0.0.1:5901", "tailscale --socket=/run/tailscale/tailscaled.sock up --ssh"):
            self.assertIn(expected, output)
        self.assertFalse((self.bin / "service-calls").exists())
