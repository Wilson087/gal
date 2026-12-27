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
        from main import GameWindow, AppConfig, Project, key
        from pathlib import Path
        from core.events import GameState

        original = pyglet.window.Window.__init__

        def hidden(self, *args, **kwargs):
            original(self, *args, visible=False, **kwargs)

        with tempfile.TemporaryDirectory(dir=".") as root:
            with patch.object(pyglet.window.Window, "__init__", hidden):
                config = AppConfig.from_project(Project.load(Path(".")))
                config.save_path = root
                window = GameWindow(config)
            game = window._game
            ui = game.ui_manager
            panel = ui.settings
            menu = game.story_menu
            press = window.on_key_press
            from contextlib import chdir
            game.flags.update(radio_seen=True, pier_seen=True)
            with patch.object(game.resource_manager, "get_image", wraps=game.resource_manager.get_image) as load:
                game._on_menu_select(tag="cg_gallery")
                gallery = game.cg_gallery
                game.update(.4)
                window.on_draw()
                game.on_click(965, 370)
                assert gallery._index is None
                assert not any("两封信" in str(c) for c in load.call_args_list)
            game.on_click(268, 370)
            assert gallery._index == 0
            press(key.LEFT, 0)
            assert gallery._index == 1
            game.update(.4)
            window.on_mouse_scroll(640, 360, 0, 3)
            game.on_click(640, 360)
            game.handle_mouse_drag(750, 310)
            game.handle_mouse_release(750, 310)
            game.update(.1)
            window.on_draw()
            image = gallery.ui.by_id["viewer"]
            assert image.zoom > 1 and image.dx > 0
            press(key.HOME, 0)
            assert image.zoom == 1 and image.dx == 0
            press(key.ESCAPE, 0)
            assert game.state == GameState.CG_GALLERY and gallery._index is None
            press(key.ESCAPE, 0)
            assert game.state == GameState.TITLE and not gallery.visible
            game._on_menu_select(tag="character_viewer")
            viewer = game.character_viewer
            game.on_click(216, 454)
            assert viewer._current_char == "mio"
            press(key.RIGHT, 0)
            game.update(.4)
            old = viewer.ui.by_id["viewer"].paths
            with patch.object(game.resource_manager, "get_image", return_value=None):
                press(key.RIGHT, 0)
            assert viewer.ui.by_id["viewer"].paths == old
            with chdir(root):
                game.on_click(1100, 93)
                window.on_draw()
                assert any(p.stat().st_size > 1000 for p in Path(".").glob("screenshot_*.png"))
            press(key.ESCAPE, 0)
            assert not viewer.visible and game.state == GameState.TITLE
            game._on_menu_select(tag="new_game")
            for _ in range(6):
                game.update(.01)
            saved = game.script_executor.checkpoint
            assert saved is not None
            first_id = game.script_executor.dialogue_id
            panel.preferences.read_only_skip = True
            game._read_ids.clear()
            press(key.F7, 0)
            assert not game.fast_forward
            ui.dialog.finish()
            assert first_id in game._read_ids
            press(key.F7, 0)
            assert game.fast_forward
            for _ in range(6):
                game.update(.06)
            assert not game.fast_forward and game.script_executor.dialogue_id != first_id
            assert game.script_executor.dialogue_id not in game._read_ids
            press(key.F5, 0)
            press(key.ESCAPE, 0)
            assert game.script_executor.dialogue_id not in game._read_ids
            panel.preferences.read_only_skip = False
            game._start_new_game()
            for _ in range(6):
                game.update(.15)
            game.on_click(1095, 55)
            assert not ui.dialog.visible
            press(key.F8, 0)
            press(key.ESCAPE, 0)
            assert not panel.visible and not ui.dialog.visible
            press(key.ESCAPE, 0)
            assert ui.dialog.visible and game.script_executor.checkpoint == saved
            for symbol, action in [(key.F1, "about"), (key.F2, "save"),
                                   (key.F3, "load"), (key.F4, "title")]:
                press(symbol, 0)
                assert menu.mode == action
                press(key.ESCAPE, 0)
            press(key.F2, 0)
            game.on_click(255, 460)
            assert game.save_system.load(1).line_index == saved
            game.handle_mouse_motion(575, 478)
            game.update(.05)
            window.on_draw()
            assert menu.ui.hover is not None
            game.on_click(575, 478)
            assert menu.deleting
            press(key.ESCAPE, 0)
            assert menu.mode == "save" and not menu.deleting
            press(key.ESCAPE, 0)
            press(key.F3, 0)
            game.on_click(255, 460)
            assert menu.confirm == 1
            game.on_click(720, 285)
            game.update(.05)
            game.update(.05)
            assert game.script_executor.checkpoint == saved and not menu.mode
            press(key.F3, 0)
            game.on_click(575, 478)
            game.on_click(720, 285)
            assert menu.mode == "load" and not game.save_system.list_slots()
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
            assert panel.ui.by_id["return_title"].visible
            game.handle_mouse_motion(390, 400)
            assert "Shift + F2" in panel.ui.by_id["help"].text
            for i in range(6):
                game.on_click(294 + i * 176, 600)
                game.update(.5)
                window.on_draw()
                assert panel.page == i and panel.pages[i].visible
                assert sum(page.visible for page in panel.pages) == 1
            panel.select_page(3)
            bar = panel.ui.by_id["voice"].track
            game.on_click(int(bar.x + bar.width / 2), round(720-bar.y))
            game.handle_mouse_drag(-1, 0)
            assert game.audio.get_volume("voice") == 0
            press(key.LEFT, 0)
            assert panel.ui.capture is None
            game.handle_mouse_drag(9999, 0)
            assert game.audio.get_volume("voice") == 0
            game.handle_mouse_release(0, 0)
            game.on_click(1010, 41)
            assert menu.mode == "reset"
            game.on_click(720, 285)
            assert panel.visible and game.audio.get_volume("voice") == 1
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
            game.update(.4)
            window.on_draw()
            before = ui.dialog.history_with_current()
            press(key.F5, 0)
            history = ui.backlog
            assert history.visible and history.view.offset == history.view.maximum > 0
            assert len(history.view.rows) <= 7
            window.on_mouse_scroll(630, 345, 0, 1)
            game.update(.1)
            assert history.view.offset < history.view.maximum
            window.on_draw()
            press(key.HOME, 0)
            game.update(.1)
            assert history.view.offset == 0
            game.on_click(1156, 570)
            game.handle_mouse_drag(1156, 20)
            game.handle_mouse_release(1156, 20)
            assert history.view.offset == history.view.maximum and history.ui.capture is None
            press(key.PAGEUP, 0)
            assert history.view.offset < history.view.maximum
            press(key.END, 0)
            press(key.PAGEDOWN, 0)
            assert not history.visible and ui.choice.visible
            assert ui.dialog.history_with_current() == before
            assert ui.choice.ui.focus is None
            game.on_click(136, 55)
            assert menu.mode == "save"
            game.on_click(255, 460)
            press(key.ESCAPE, 0)
            game.on_click(212, 55)
            assert menu.mode == "load"
            game.on_click(255, 460)
            game.on_click(720, 285)
            for _ in range(6):
                game.update(.1)
            assert ui.choice.visible and ui.dialog.history_with_current() == before
            assert ui.dialog.ui.by_id["body"].text == before[-1]["text"]
            assert ui.choice.ui.focus is None
            press(key.TAB, 0)
            press(key.RIGHT, 0)
            assert ui.choice.ui.focus is ui.choice.ui.by_id["choices"].children[1]
            press(key.ENTER, 0)
            game.update(.1)
            assert game.script_executor.flags["trusted_mio"]
            assert "先问澪" in next(entry["text"] for entry in ui.dialog.get_history() if entry.get("kind")=="choice")
            assert game.state == GameState.NOVEL
            game.shutdown()
            window.close()
    """
    subprocess.run([sys.executable, "-c", textwrap.dedent(code)], check=True,
                   cwd=Path(__file__).resolve().parents[1], timeout=60)
