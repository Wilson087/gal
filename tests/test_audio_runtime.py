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
        audio.play_voice(Silence(1))
        audio._voice_player.dispatch_event("on_eos")
        assert audio._voice_player.source is None
        audio.shutdown()
    """
    subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)],
        cwd=Path(__file__).resolve().parents[1], check=True, timeout=20,
    )
