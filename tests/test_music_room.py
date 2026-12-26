"""验证项目音频、UI 迁移、鼠标和快捷键，隔离玩家偏好与解锁数据。"""
from pathlib import Path
import subprocess
import sys
import textwrap

import pytest


@pytest.mark.skipif(sys.platform != "win32", reason="使用 Windows 媒体解码器及 OpenGL")
def test_music_room_runtime():
    code = """
        import sys, tempfile, json
        from pathlib import Path
        from unittest.mock import patch
        import pyglet
        pyglet.options.audio = ("silent",)
        sys.path.insert(0, "src")
        from main import GameWindow, AppConfig, Project, key
        from core.events import GameState
        from graphics.music import MusicRoom
        from pyglet.media.synthesis import Silence

        original = pyglet.window.Window.__init__
        def hidden(self, *args, **kwargs):
            original(self, *args, visible=False, **kwargs)

        with tempfile.TemporaryDirectory() as root:
            config = AppConfig.from_project(Project.load(Path(".")))
            config.save_path = root
            with patch.object(pyglet.window.Window, "__init__", hidden):
                window = GameWindow(config)
            game = window._game
            room = game.music_room
            audio = game.audio
            def click(name):
                b = room.ui.by_id[name].bounds
                x, y = round(b.x+b.width/2), round(720-b.y-b.height/2)
                game.on_click(x, y)
                game.handle_mouse_release(x, y)
                game.update(.05)
            def press(symbol):
                window.on_key_press(symbol, 0)
                game.update(.1)
            game.update(1)
            audio.play_bgm(Silence(180))
            bgm = audio._bgm_player
            room.hide()
            assert bgm.playing
            game._on_menu_select(tag="music_room")
            game.update(.5)
            window.on_draw()
            press(key.SPACE)
            assert audio.preview_state() is None and bgm.playing
            assert not any(row.enabled for row in room.playlist.rows)
            press(key.ESCAPE)
            game.flags.update(tide_heard=True, reverse_heard=True, letter_heard=True)
            game._on_menu_select(tag="music_room")
            assert room.ui.focus is None
            game.on_click(750, 400)
            assert audio.preview_state() is None
            game.on_click(750, 486)
            assert audio.preview_state().playing and not bgm.playing
            press(key.SPACE)
            assert not audio.preview_state().playing
            seek = room.ui.by_id["seek"].track
            y = round(720-seek.y)
            game.on_click(int(seek.x+50), y)
            game.handle_mouse_drag(round(seek.x+seek.width/2), y)
            assert audio.preview_state().position < 5
            game.handle_mouse_release(0, y)
            paused = audio.preview_state()
            assert not paused.playing and abs(paused.position/paused.duration-.5) < .01
            game.on_click(int(seek.x+50), y)
            game.handle_mouse_drag(round(seek.x+seek.width*.8), y)
            window.on_deactivate()
            window.on_draw()
            assert game.paused
            window.on_activate()
            game.handle_mouse_release(0, y)
            game.update(.1)
            assert room.ui.capture is None and audio.preview_state() == paused
            assert abs(room.ui.by_id["seek"].current-.5) < .01
            click("play")
            assert audio.preview_state().position >= paused.position
            assert audio.preview_state().playing
            press(key.RIGHT)
            assert room._index == 2 and room.ui.by_id["title"].text == "反面"
            click("next")
            assert room._index == 3
            click("loop")
            audio._preview.dispatch_event("on_eos")
            assert audio.preview_state().playing
            click("loop")
            audio._preview.dispatch_event("on_eos")
            game.update(.1)
            assert not room._active and room.ui.by_id["play"].text == "重播"
            click("play")
            old = audio._preview
            with patch.object(game.resource_manager, "open_music", return_value=None):
                click("next")
                assert "无法播放" in room.ui.by_id["hint"].text
                assert audio._preview is old and room._index == 3
            volume = room.ui.by_id["volume"].track
            game.on_click(round(volume.x+volume.width*.4), round(720-volume.y))
            game.handle_mouse_release(0, 0)
            assert abs(audio.get_volume("bgm")-.4)<.01
            assert json.loads(Path(root, "preferences.json").read_text())["bgm"] == audio.get_volume("bgm")
            window.on_draw()
            click("stop")
            assert not bgm.playing and audio.preview_state() is None
            press(key.ESCAPE)
            assert game.state == GameState.TITLE and bgm.playing and not room.visible
            assert game.ui_manager.settings.preferences.values["bgm"] == audio.get_volume("bgm")
            game.flags.clear()
            game.flags["tide_heard"] = True
            game._on_menu_select(tag="music_room")
            click("play")
            previous = audio._preview
            with patch.object(game.resource_manager, "open_music", return_value=None):
                click("previous")
            assert audio._preview is previous and audio.preview_state().playing
            press(key.ESCAPE)
            assert bgm.playing
            # 不带项目布局的曲库，验证虚拟行回收后播放的是对应的原始曲目。
            fallback = MusicRoom(game.layers.batch, pyglet.graphics.Group(), 1280, 720,
                                 game.resource_manager, audio, {}, config.music_data)
            fallback._tracks = [dict(title=str(i), file="bgm/潮汐表.mp3") for i in range(50)]
            fallback.show()
            fallback.handle_scroll(-100, 500, 450)
            fallback.update(.1)
            assert len(fallback.playlist.rows) <= 5
            fallback.handle_click(500, 553)
            assert fallback._index == 46
            fallback.change(1)
            assert fallback._index == 47
            fallback.hide()
            assert bgm.playing
            # 失败的剧情 BGM 请求不应写进存档，也不应停掉正在播放的音乐。
            game._track = "潮汐表"
            game._on_bgm(track="missing-track")
            assert game._track == "潮汐表" and bgm.playing
            game.shutdown()
            window.close()
    """
    subprocess.run([sys.executable, "-c", textwrap.dedent(code)], check=True,
                   cwd=Path(__file__).resolve().parents[1], timeout=60)
