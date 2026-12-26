import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch


BIN = Path(__file__).resolve().parents[1] / "core/bin"


class NobleMenu(unittest.TestCase):
    def setUp(self):
        ctx = tempfile.TemporaryDirectory()
        self.addCleanup(ctx.cleanup)
        self.root = Path(ctx.name).resolve()
        self.ui = runpy.run_path(str(BIN / "omarchy-menu-ui"))["dispatch"].__globals__
        self.n = self.ui["noble"]()["execute"].__globals__
        self.actions = self.ui["actions"]()["save"].__globals__
        self.actions["CONFIG"] = self.root/"prefs"
        self.dns = self.root/"resolv.conf"
        self.dns.write_bytes(b"search example.test\r\n  nameserver 127.0.0.1\r\noptions edns0")
        self.n.update(ROOT=self.root, RESOLVER=self.dns, MIRROR=self.root/"mirror", QUEUE=self.root/"queue")
        self.engine = dict(desktop_language=lambda:"en",waybar_profile=lambda:(None,None,{},False))
        self.ui.update(theme_engine=lambda:self.engine,session_running=lambda _:False,wofi_pick=Mock(),wl_env=lambda:{})
        env = patch.dict(os.environ, OMARCHY_RUNTIME_KIND="proot-app", OMARCHY_ANDROID_UPDATES="")
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("OMARCHY_GITHUB_MIRROR",None)

    def choose(self, key, *responses):
        self.ui["wofi_pick"].side_effect = list(responses)
        self.ui["dispatch"](key, {"action":"never executed"}, key)

    def test_network_group_preserves_status_and_checks_presets(self):
        group = "setup.network"
        data = {key:{"label":key} for key in ["setup",group,group+".dns",group+".dns.google",group+".dns.dhcp"]}
        model = self.ui["MenuModel"](data,{})
        self.assertEqual([v[0] for v in model.rows(group).values()], [group+".dns",group+".status"])
        self.assertTrue(model.state(group+".dns.dhcp")[1])
        self.assertNotIn(group+".qr",model.guest)
        self.assertIn(group+".status",model.guest)
        self.assertNotIn("setup-security",model.guest)

    def test_dns_exact_round_trip_and_conflict(self):
        original = self.dns.read_bytes()
        for preset in [*self.n["DNS"],"custom"]:
            servers = ["2001:db8::1","127.0.0.1"]
            data = self.n["dns_bytes"](original,preset,servers)
            self.assertEqual(self.n["resolver"](data),(preset,original))
            self.assertEqual(self.n["dns_bytes"](original,"dhcp"),original)
            with self.assertRaises(ValueError):
                self.n["resolver"](data+b"# personal")
        self.choose("setup.network.dns.google","")
        self.assertEqual(self.dns.read_bytes(),original)
        self.choose("setup.network.dns.custom","192.0.2.5","Ubuntu DNS · 192.0.2.5")
        self.assertEqual(self.n["resolver"](self.dns.read_bytes())[0],"custom")
        self.choose("setup.network.dns.dhcp","Ubuntu DNS · Restore original")
        self.assertEqual(self.dns.read_bytes(),original)
        for text in ("", "localhost", "0.0.0.0", "::1%eth0","8.8.8.8 #foo", "1.1.1.1 "*4):
            with self.assertRaises(ValueError):
                self.n["addresses"](text)
        with self.assertRaises(ValueError):
            self.n["replace"](self.dns,b"changed",b"x")
        alias = self.root/"link"
        alias.symlink_to(self.dns)
        with self.assertRaises(ValueError):
            self.n["regular"](alias)

    def test_mirror_preserves_other_keys_and_overrides(self):
        p=self.root/"mirror"
        config = {"mode":"custom","custom_prefix":"https://example.test/","other":True}
        p.write_text(json.dumps(config))
        self.choose("setup.region.edition.cn","GitHub releases only · third-party mirrors")
        self.assertEqual(json.loads(p.read_bytes()),dict(config,mode="accel"))
        self.choose("setup.region.edition.global","Cancel")
        self.assertEqual(json.loads(p.read_bytes()),dict(config,mode="accel"))
        os.environ["OMARCHY_GITHUB_MIRROR"]="direct"
        self.assertNotIn("setup.region.edition.global",self.n["capabilities"](self.ui)[0])

    def test_only_bound_android_prompts_and_no_external_intent(self):
        with self.assertRaises(ValueError):
            self.n["host_request"]("wifi")
        with patch.dict(self.n,host_session=lambda:"system-qa"):
            with self.assertRaises(ValueError):
                self.n["host_request"]("reboot")
            self.choose("system.logout")
            data, = (self.root/"queue").glob("*.json")
            self.assertEqual(json.loads(data.read_text()),dict(action="desktop_menu",target="logout",session="system-qa"))

    def test_widgets_manage_only_owned_instances(self):
        self.choose("setup.plugin.add","Seconds","Left / top")
        self.choose("setup.plugin.clone","1  Seconds · Left / top","Right / bottom")
        self.choose("setup.plugin.disable","1  Seconds · Left / top")
        prefs = self.actions["preferences"]()
        self.assertEqual(prefs["waybar-widgets"],[["seconds","left",False],["seconds","right",True]])
        modules={"modules-left":["personal"],"modules-right":[]}
        with patch("runpy.run_path",return_value={"preferences":lambda:prefs}):
            self.n["extend_waybar"](modules,False)
        self.assertEqual(modules["modules-left"],["personal"])
        self.assertEqual(modules["modules-right"],["clock#omarchy1"])
        with self.assertRaises(ValueError):
            self.n["widgets"]({"waybar-widgets":[["not-a-widget","right",True]]})
        self.choose("setup.plugin.remove","2  Seconds · Right / bottom","Cancel")
        self.assertEqual(self.actions["preferences"](),prefs)
        self.choose("setup.plugin.remove","2  Seconds · Right / bottom","Remove Seconds")
        self.assertEqual(len(self.actions["preferences"]()["waybar-widgets"]),1)
        self.engine["waybar_profile"]=lambda:(None,None,None,False)
        self.assertNotIn("setup.plugin.add", self.n["capabilities"](self.ui)[0])

    def test_updates_only_standalone_checked_out_user_clones(self):
        folder=self.root/".config/omarchy/themes"
        (folder/"test/.git").mkdir(parents=True)
        (folder/"linked").symlink_to(folder/"test")
        (folder/"other").mkdir()
        (folder/"other/.git").write_text("gitdir: elsewhere")
        self.assertEqual(self.n["repositories"]("themes"),{"test":folder/"test"})
        with patch("subprocess.check_output", return_value=b" M personal") as run:
            with self.assertRaises(ValueError):
                self.n["update_clone"](folder/"test")
            self.assertEqual(run.call_count,1)

    def test_publish_no_link_clobber_or_orphan_under_proot(self):
        parent = self.root/"stage"
        parent.mkdir()
        source, target = parent/"desktop", self.root/"result"
        source.write_bytes(b"new")
        publish = self.n["publish_new"]
        with patch("os.link", side_effect=AssertionError("PRoot would create a dangling alias")):
            target.write_bytes(b"owner")
            with self.assertRaises(FileExistsError):
                publish(source,target)
            self.assertEqual(target.read_bytes(),b"owner")
            target.unlink()
            target.symlink_to(self.root/"other")
            with self.assertRaises(FileExistsError):
                publish(source,target)
            self.assertTrue(target.is_symlink())
            target.unlink()
            with patch.object(Path,"replace",side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    publish(source,target)
                self.assertFalse(target.exists())
            publish(source,target)
            parent.rmdir()
            self.assertFalse(target.is_symlink())
            self.assertEqual(target.read_bytes(),b"new")
