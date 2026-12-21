"""子进程使用真实 pyglet 键值、隐藏窗口和临时玩家目录。"""
from pathlib import Path
import subprocess
import sys
import textwrap
import unittest


@unittest.skipUnless(sys.platform == "win32", "使用 Windows 字体和 OpenGL")
def test_shortcut_dispatch():
    code = """
        import sys
        import tempfile
        from unittest.mock import patch

        import pyglet
        sys.path.insert(0, "src")
        pyglet.options.audio = ("silent",)
        from main import GameWindow, AppConfig, key
        from core.events import GameState

        original = pyglet.window.Window.__init__

        def hidden(self, *args, **kwargs):
            original(self, *args, visible=False, **kwargs)

        with tempfile.TemporaryDirectory(dir=".") as root:
            with patch.object(pyglet.window.Window, "__init__", hidden):
                window = GameWindow(AppConfig(save_path=root))
            game = window._game
            ui = game.ui_manager
            panel = ui.settings
            menu = game.story_menu
            press = window.on_key_press
            game._on_menu_select(tag="new_game")
            for _ in range(6):
                game.update(.15)
            saved = game.script_executor.checkpoint
            assert saved is not None
            for symbol, action in [(key.F1, "about"), (key.F2, "save"),
                                   (key.F3, "load"), (key.F4, "title")]:
                press(symbol, 0)
                assert menu.mode == action
                press(key.ESCAPE, 0)
            press(key.F5, 0)
            assert ui.backlog.visible
            press(key.PAGEDOWN, 0)
            assert not ui.backlog.visible
            press(key.F6, 0)
            assert ui.dialog.auto
            press(key.F7, 0)
            assert game.fast_forward and not ui.dialog.auto
            press(key.F7, 0)
            assert not game.fast_forward
            press(key.F8, 0)
            press(key.LEFT, 0)
            assert panel.page == 5
            press(key.F2, 0)
            assert not menu.mode
            window.on_draw()
            press(key.F8, 0)
            press(key.F9, 0)
            assert "没有配音" in game._notice.text
            press(key.F2, key.MOD_SHIFT)
            assert game.quick_saves.load(0).line_index == saved
            assert not game.save_system.list_slots()
            press(key.F3, key.MOD_SHIFT)
            assert menu.mode == "quick_load"
            press(key.TAB, 0)
            press(key.RIGHT, 0)
            press(key.ENTER, 0)
            game.update(.05)
            game.update(.05)
            assert game.script_executor.checkpoint == saved and not menu.mode
            press(key.LCTRL, 0)
            assert game.fast_forward
            window.on_key_release(key.LCTRL, 0)
            assert not game.fast_forward
            press(key.F7, 0)
            for _ in range(500):
                game.update(.1)
                if ui.choice.visible:
                    break
            assert ui.choice.visible and not game.fast_forward
            press(key.TAB, 0)
            press(key.RIGHT, 0)
            assert ui.choice._selected_index == 1
            press(key.ENTER, 0)
            game.update(.1)
            assert game.script_executor.flags["trusted_mio"]
            assert game.state == GameState.NOVEL
            game.shutdown()
            window.close()
    """
    subprocess.run([sys.executable, "-c", textwrap.dedent(code)], check=True,
                   cwd=Path(__file__).resolve().parents[1], timeout=60)
