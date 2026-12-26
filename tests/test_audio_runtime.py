"""独立进程运行真实 pyglet，避免 tests._mocks 替换播放器。"""
from pathlib import Path
import subprocess
import sys
import textwrap


def test_pyglet_audio_lifecycle() -> None:
    code = """
        import pyglet
        pyglet.options.shadow_window = False
        pyglet.options.audio = ("silent",)
        from pyglet.media.synthesis import Silence
        from src.audio.audio_manager import AudioManager

        audio = AudioManager()
        first, second = Silence(1), Silence(2)
        audio.play_bgm(first)
        old = audio._bgm_player
        assert old.source is first
        old.dispatch_event("on_eos")
        assert old.source is first and old.playing
        audio.set_volume("bgm", 0)
        audio.play_bgm(second, volume=0.7, loop=False)
        new = audio._bgm_player
        assert new.source is second and old.source is None
        assert new.volume == 0
        audio.set_volume("master", 0.5)
        audio.set_volume("bgm", 1)
        assert abs(new.volume - 0.35) < 1e-5
        new.dispatch_event("on_eos")
        assert new.source is None
        audio.play_bgm(Silence(2), volume=1)
        audio.play_bgm(Silence(3), volume=0.8, crossfade=1)
        audio._fade_step(0.5)
        assert abs(audio._outgoing.volume - 0.25) < 1e-5
        assert abs(audio._bgm_player.volume - 0.2) < 1e-5
        audio._fade_step(0.5)
        assert audio._outgoing.source is None
        audio.stop_bgm(fade_out=1)
        audio.set_volume("bgm", 0)
        audio._fade_step(1)
        assert audio._bgm_player.source is None
        # 在交叉淡化期间试听，暂停只影响试听流，退出后两条原始流继续混音。
        audio.set_volume("bgm", .8)
        audio.play_bgm(Silence(7))
        audio.play_bgm(Silence(11), crossfade=1)
        audio._fade_step(.25)
        decks = (audio._bgm_player, audio._outgoing)
        sources = [deck.source for deck in decks]
        assert audio.play_preview(Silence(20))
        preview = audio._preview
        assert all(not deck.playing for deck in decks)
        audio._fade_step(.5)
        assert audio._fade_elapsed == .25
        assert abs(preview.volume - .28) < .00001
        audio.set_volume("master", .25)
        assert abs(preview.volume - .14) < .00001
        assert audio.toggle_preview() and not preview.playing
        assert audio.seek_preview(.45)
        assert audio.preview_state().position == 9
        audio.pause_all()
        audio.resume_all()
        assert not preview.playing
        assert audio.toggle_preview() and preview.playing and preview.time >= 9
        audio.set_preview_loop(True)
        preview.dispatch_event("on_eos")
        assert preview.playing and preview.time < 1
        audio.set_preview_loop(False)
        preview.dispatch_event("on_eos")
        assert audio.preview_state() is None
        audio.stop_preview()
        assert all(not deck.playing for deck in decks)
        audio.end_preview()
        assert [deck.source for deck in decks] == sources
        assert all(deck.playing for deck in decks)
        audio._fade_step(.75)
        assert audio._outgoing.source is None
        audio.play_preview(Silence(10))
        audio.pause_all()
        audio.end_preview()
        assert not audio._bgm_player.playing
        audio.resume_all()
        assert audio._bgm_player.playing
        audio.play_stage(Silence(3))
        stage = audio._stage
        audio.pause_stage(True)
        assert not stage.playing and audio._bgm_player.playing
        audio.pause_stage(False)
        assert stage.playing
        audio.stop_stage()
        audio.pause_stage(False)
        assert not stage.playing and audio._stage is None
        audio.play_voice(Silence(1))
        audio._voice_player.dispatch_event("on_eos")
        assert audio._voice_player.source is None
        audio.shutdown()
    """
    subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)],
        cwd=Path(__file__).resolve().parents[1], check=True, timeout=20,
    )
