# SPDX-License-Identifier: GPL-3.0-or-later
"""Check Android on-screen keyboard dispatch without a live Sway session."""

import importlib.util
import itertools
from pathlib import Path
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    "deck_key_bridge", Path(__file__).resolve().parents[1] / "core/bin/omarchy-deck-bridge.py"
)
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)


class DeckKeys(unittest.TestCase):
    def dispatch(self, key, **modifiers):
        env = {"SWAYSOCK": "fixture"}
        with patch.object(bridge, "run_bg") as command, \
             patch.object(bridge, "wl_env", return_value=env), \
             patch.object(bridge.subprocess, "Popen") as process:
            bridge.handle_key({"key": key, **modifiers})
        if command.called:
            command.assert_called_once()
            process.assert_not_called()
            return command.call_args.args[0]
        if process.called:
            process.assert_called_once()
            self.assertFalse(process.call_args.kwargs.get("shell"))
            self.assertEqual(process.call_args.kwargs["env"], env)
            return process.call_args.args[0]
        return None

    def test_only_exact_super_w_or_q_closes_a_window(self):
        for key in ("w", "q"):
            for flags in itertools.product((False, True), repeat=4):
                mods = dict(zip(("super", "ctrl", "alt", "shift"), flags))
                with self.subTest(key=key, **mods):
                    action = self.dispatch(key, **mods)
                    if flags == (True, False, False, False):
                        self.assertEqual(action, "swaymsg kill")
                    else:
                        self.assertIsInstance(action, list)
                        pressed = [name for name, held in zip(("logo", "ctrl", "alt", "shift"), flags) if held]
                        self.assertEqual(action, ["wtype"] +
                                         [part for mod in pressed for part in ("-M", mod)] +
                                         ["-k", key] +
                                         [part for mod in reversed(pressed) for part in ("-m", mod)])

    def test_documented_shortcuts_and_existing_screen_keyboard_aliases(self):
        menu = "/usr/local/bin/omarchy-menu-ui"
        for key, action in {
            "space": menu + " apps", "m": menu, "k": menu + " keybindings",
            "Escape": menu + " system", "d": "/usr/local/bin/omarchy-dock toggle",
            "i": "/usr/local/bin/omarchy-toggle-ime", "Return": "alacritty",
            "j": "swaymsg layout toggle split", "t": "swaymsg floating toggle",
            "f": "swaymsg fullscreen toggle", "Tab": "swaymsg workspace next",
            "Left": "swaymsg focus left", "3": "swaymsg workspace number 3",
        }.items():
            with self.subTest(key=key):
                self.assertEqual(self.dispatch(key, super=True), action)
        self.assertEqual(self.dispatch("space", super=True, alt=True), menu)
        self.assertEqual(self.dispatch("Tab", super=True, shift=True), "swaymsg workspace prev")
        self.assertEqual(self.dispatch("Left", super=True, shift=True), "swaymsg move left")
        self.assertEqual(self.dispatch("3", super=True, shift=True),
                         "swaymsg 'move container to workspace number 3; workspace number 3'")

    def test_unhandled_combinations_reach_sway_with_all_modifiers(self):
        for key, mods, held in (
            ("a", {"super": True}, ["logo"]),
            ("Tab", {"alt": True}, ["alt"]),
            ("Return", {"shift": True}, ["shift"]),
            ("Left", {"super": True, "ctrl": True}, ["logo", "ctrl"]),
            ("2", {"super": True, "alt": True}, ["logo", "alt"]),
            ("space", {"super": True, "shift": True}, ["logo", "shift"]),
            ("space", {"super": True, "alt": True, "ctrl": True}, ["logo", "ctrl", "alt"]),
        ):
            with self.subTest(key=key, mods=mods):
                self.assertEqual(self.dispatch(key, **mods), ["wtype"] +
                                 [part for mod in held for part in ("-M", mod)] +
                                 ["-k", key] +
                                 [part for mod in reversed(held) for part in ("-m", mod)])

    def test_invalid_packets_cannot_trigger_shortcuts(self):
        for key, mods in (("w", {"super": "false"}), ("q", {"super": True, "ctrl": None}),
                          ("", {}), (None, {"super": True}), (["w"], {"super": True})):
            with self.subTest(key=key, mods=mods):
                self.assertIsNone(self.dispatch(key, **mods))
