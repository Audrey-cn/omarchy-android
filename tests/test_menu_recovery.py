import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch, Mock

BIN = Path(__file__).resolve().parents[1] / 'core/bin'
ACTION = runpy.run_path(str(BIN / 'omarchy-menu-ui'))['execute_item_action']


class MenuRecoveryTests(unittest.TestCase):
    def test_unknown_removal_never_offers_to_delete_unrelated_launchers(self):
        terminal, picker = Mock(), Mock()
        with patch.dict(ACTION.__globals__, run_in_terminal=terminal, wofi_pick=picker, software_entries=lambda: {}):
            for route in ('remove.factory-reset', 'remove.ai.desktop.other', 'remove.unknown'):
                ACTION(route, {'action': 'unexpected'}, 'Fixture')
                terminal.assert_not_called()
                self.assertNotIn('unexpected', str(picker.call_args))
        self.assertEqual(picker.call_count, 3)

    def test_webapp_list_excludes_other_files_and_requires_confirmation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            app = root / 'A B.desktop'
            doc = root / 'Personal.desktop'
            text = '[Desktop Entry]\nExec=/usr/local/bin/omarchy-launch-webapp "https://example.org"\n'
            app.write_text(text)
            doc.write_text('[Desktop Entry]\nExec=alacritty\n')
            (root / 'Link.desktop').symlink_to(app)
            for accept in (False, True):
                seen = []
                def pick(prompt, rows, *args):
                    seen.append(rows)
                    return rows[-1] if len(seen) == 1 or accept else ''
                with patch.dict(ACTION.__globals__, run_in_terminal=Mock(side_effect=AssertionError), wofi_pick=pick, APP_DIR=root):
                    ACTION('remove.webapp', {}, '网页应用')
                self.assertEqual(seen[0], [app.name])
                self.assertTrue(seen[1][-1].endswith(app.name))
                self.assertEqual(app.exists(), not accept)
                self.assertTrue(doc.is_file())
                self.assertTrue((root / 'Link.desktop').is_symlink())

    def test_webapp_changed_during_confirmation_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory).resolve() / 'Test.desktop'
            app.write_text('[Desktop Entry]\nExec=omarchy-launch-webapp "https://example.org"\n')
            def pick(prompt, rows, *args):
                if len(rows) == 2:
                    app.write_text('[Desktop Entry]\nExec=other\n')
                return rows[-1]
            with patch.dict(ACTION.__globals__, run_in_terminal=Mock(side_effect=AssertionError), wofi_pick=pick, APP_DIR=app.parent):
                ACTION('remove.webapp', {}, '网页应用')
            self.assertIn('Exec=other', app.read_text())

    def test_font_and_language_providers_do_not_consume_upstream_actions(self):
        dispatch = Mock()
        with patch.dict(ACTION.__globals__, choose_provider=dispatch, run_in_terminal=Mock(side_effect=AssertionError)):
            for key in ('appearance.font', 'setup.region.language'):
                ACTION(key, {'action': 'unexpected'}, '样本')
                dispatch.assert_called_with(key)
        self.assertEqual(dispatch.call_count, 2)

    def test_android_snapshots_request_the_existing_confirmation_screen_only(self):
        request = Mock(return_value=True)
        with patch.dict(os.environ, OMARCHY_RUNTIME_KIND='proot-app'), \
             patch.object(runpy, 'run_path', return_value={'request_android_maintenance': request}), \
             patch.dict(ACTION.__globals__, run_in_terminal=Mock(side_effect=AssertionError)):
            for route in ('system.snapshots', 'system.snapshots.restore'):
                request.reset_mock()
                ACTION(route, {}, '快照')
                request.assert_called_once_with()

    def test_unsupported_install_does_not_silently_install_a_different_target(self):
        for key in ('install.ai.cli.codex', 'install.ai.cli.claude', 'install.ai.desktop.opencode',
                    'install.aur', 'install.development.docker-dbs', 'install.windows', 'install.gaming.retro-launcher'):
            with self.subTest(key=key), patch.dict(ACTION.__globals__, wofi_pick=Mock(), run_in_terminal=Mock()) as ctx:
                ACTION(key, {}, 'Sample')
                ctx['run_in_terminal'].assert_not_called()
                ctx['wofi_pick'].assert_called_once()

    def test_physical_keyboard_guide_reads_active_sway_bindings(self):
        menu = ACTION.__globals__
        with patch.dict(menu, wl_env=lambda: {}, wofi_pick=Mock()) as ctx, \
             patch.dict(os.environ, OMARCHY_RUNTIME_KIND='proot-app'), \
             patch.object(menu['subprocess'], 'check_output', return_value=
                          '{"config":"set $mod Mod4\\nset $alt Mod1\\nbindsym $mod+$alt+space exec /usr/local/bin/omarchy-menu-ui\\nbindsym $mod+d exec /usr/local/bin/omarchy-dock toggle\\nbindsym $mod+k exec private-command"}'):
            self.assertTrue(ctx['handle_special_route']('learn.keybindings'))
            lines = '\n'.join(ctx['wofi_pick'].call_args.args[1])
            self.assertIn('Super + Alt + Space', lines)
            self.assertIn('Super + D', lines)
            self.assertNotIn('private-command', lines)
            self.assertNotIn('Ctrl + R', lines)
