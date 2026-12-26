"""音乐鉴赏的曲库、试听状态与统一界面适配。"""
from __future__ import annotations

from collections.abc import Callable, Iterable
import logging
from typing import TYPE_CHECKING

from pyglet.graphics import Batch, Group
from pyglet.window import key

from ui import Button, Ellipse, Fill, Primitive, Rect, Slider, Text, UIEvent, VirtualList
from .dialogue import StoryLayer
from .spring import INK, MUTED, PINK, SEA, approach, enter, tint

if TYPE_CHECKING:
    from audio.audio_manager import AudioManager
    from systems.resource import ResourceManager

logger = logging.getLogger(__name__)


def _clock(seconds: float) -> str:
    minutes, seconds_left = divmod(int(seconds), 60)
    return f"{minutes:02d}:{seconds_left:02d}"


class TrackButton(Button):
    """虚拟列表中复用的单曲按钮。"""

    def __init__(self, text: str, number: str, status: str, background: str = "#EFF6F8",
                 highlight: str = "#FFE4ED", radius: float = 16, size: float = 15):
        super().__init__(text, background=background, highlight=highlight, radius=radius, size=size)
        self.number, self.status = number, status
        self.age = self.level = 0.

    def on_binding(self, prop: str, value: object) -> None:
        if prop == "number" and isinstance(value, str):
            self.number = value
        elif prop == "status" and isinstance(value, str):
            self.status = value
        else:
            super().on_binding(prop, value)

    def update(self, dt: float) -> None:
        if self.age < .3:
            self.age += dt
            self.dirty = True
        level = approach(self.level, self.focused, dt)
        if level != self.level:
            self.level, self.dirty = level, True

    def draw(self) -> Iterable[Primitive]:
        b = self.bounds
        y = round(b.y+b.height/2)
        active = self.status in ("playing", "paused")
        fg = SEA if active else INK if self.enabled else MUTED
        bg = (216, 244, 243) if active else self.background
        alpha = round(255*enter(self.age/.3))
        yield Fill(Rect(b.x, b.y+5, b.width, b.height-10), tint(bg, self.highlight, self.level),
                   self.radius, alpha)
        yield Text(self.number, b.x+39, y, PINK if active else MUTED, 13, bold=True, opacity=alpha)
        size = min(self.size, .73*(b.width-148)/max(1, len(self.text)))
        yield Text(self.text, b.x+82, y, fg, max(1, size), align="left", bold=active, opacity=alpha)
        icon = {"playing": "暂停", "paused": "继续"}.get(self.status, "播放") if self.enabled else "锁定"
        yield Text(icon, b.x+b.width-41, y, SEA if self.enabled else MUTED, 12, opacity=alpha)


class SeekBar(Slider):
    """拖动只预览时间，释放后才让流式解码器执行一次定位。"""

    def __init__(self, value: float = 0, accent: str = "#149BAF"):
        super().__init__("", value, accent=accent)

    @property
    def track(self) -> Rect:
        b = self.bounds
        return Rect(b.x+8, b.y+b.height/2-2, b.width-16, 4)

    def draw(self) -> Iterable[Primitive]:
        t = self.track
        yield Fill(t, (215, 230, 237), 2)
        if self.enabled:
            if self.knob_x > t.x:
                yield Fill(Rect(t.x, t.y, self.knob_x-t.x, t.height), self.accent)
            yield Ellipse(self.knob_x, t.y+2, 8, 8, PINK if self.pressed else self.accent)


class MusicRoom(StoryLayer):
    def __init__(self, batch: Batch, ui_group: Group, width: int, height: int,
                 resource_manager: ResourceManager, audio_manager: AudioManager,
                 flags: dict[str, bool], config_path: str):
        super().__init__(batch, ui_group, width, height, None)
        self._rm = resource_manager
        self._audio = audio_manager
        self._flags = flags
        self._config_path = config_path
        self._tracks: list[dict[str, str]] = []
        self._available: list[int] = []
        self._index: int | None = None
        self._loop = False
        self._active = False
        self._volume_dirty = False
        self._values: dict[str, object] = {}
        self.on_volume: Callable[[float], None] | None = None
        self.save_volume: Callable[[], None] | None = None
        self.ui.components.register("TrackButton", TrackButton)
        self.ui.components.register("SeekBar", SeekBar)
        actions = self.ui.actions
        actions.register("select", self._select)
        actions.register("play", lambda event: self.toggle())
        actions.register("stop", lambda event: self.stop())
        actions.register("previous", lambda event: self.change(-1))
        actions.register("next", lambda event: self.change(1))
        actions.register("loop", lambda event: self.toggle_loop())
        actions.register("volume", self._volume)

    def load_config(self) -> None:
        """从 JSON 加载曲目列表。"""
        try:
            tracks = self._rm.read_json(self._config_path).get("tracks", [])
            if not isinstance(tracks, list):
                raise ValueError("tracks 需要列表")
            self._tracks = [t for t in tracks if isinstance(t, dict) and
                            all(isinstance(t.get(k, ""), str) for k in ("title", "file", "unlock_flag"))]
        except (ValueError, OSError) as exc:
            logger.warning("音乐鉴赏配置加载失败: %s", exc)
            self._tracks = []

    @property
    def playlist(self) -> VirtualList:
        view = self.ui.by_id.get("tracks")
        if not isinstance(view, VirtualList):
            raise ValueError("音乐鉴赏需要 id 为 tracks 的 VirtualList")
        return view

    def show(self) -> None:
        from .music_default import default_music
        if self.visible:
            return
        self._index = None
        self._available.clear()
        rows = []
        for i, track in enumerate(self._tracks):
            flag = track.get("unlock_flag")
            unlocked = not flag or self._flags.get(flag, False)
            if unlocked:
                self._available.append(i)
            rows.append(dict(name=self._title(i) if unlocked else "未解锁",
                             number=f"{i+1:02d}", unlocked=unlocked, status="idle"))
        hint = "选择曲目开始试听" if self._available else "在剧情中听过的曲目会在这里解锁"
        if not rows:
            hint = "曲库中暂无曲目"
        self._values = dict(tracks=rows, count=f"已解锁   {len(self._available)}  /  {len(rows)}",
                            title="等待播放", hint=hint, play="播放", playing=False,
                            loop="单曲循环" if self._loop else "单曲播放", progress=0.,
                            position="00:00", duration="00:00", volume=self._audio.get_volume("bgm"),
                            available=bool(self._available), seekable=False)
        root = (self.ui.load(self._layout, **self._values) if self._layout
                else self.ui.build(default_music(), **self._values))
        self.ui.show(root, self._canvas)
        if not isinstance(self.ui.by_id.get("tracks"), VirtualList):
            self.ui.hide()
            raise ValueError("音乐鉴赏需要 id 为 tracks 的 VirtualList")

    def _title(self, index: int) -> str:
        return self._tracks[index].get("title") or f"曲目 {index+1:02d}"

    def _set(self, **values: object) -> None:
        for k, v in values.items():
            if self._values.get(k) != v:
                self._values[k] = v
                self.ui.set_value(k, v)

    def _select(self, event: UIEvent) -> None:
        self.toggle(self.playlist.index_of(event.target))

    def toggle(self, index: int | None = None, *, restart: bool = False) -> None:
        if not self._available:
            return
        if index is None:
            index = self._index if self._index is not None else self._available[0]
        if index not in self._available:
            return
        if self.ui.capture is not None:
            self.cancel_drag()
        if not restart and self._index == index and self._active and self._audio.preview_state():
            # 暂停当前
            if not self._audio.toggle_preview():
                self._set(hint="暂停或继续失败")
                return
        else:
            # 播放新曲目
            source = self._rm.open_music(self._tracks[index].get("file", ""))
            if source is None or not self._audio.play_preview(source, loop=self._loop):
                self._set(hint=f"第 {index+1:02d} 首无法播放，请检查文件或音频设备")
                return
            if self._index is not None:
                self.playlist.update_row(self._index, status="idle")
            self._index = index
            self._active = True
            self.playlist.reveal(index)
        state = self._audio.preview_state()
        if state is not None:
            self.playlist.update_row(index, status="playing" if state.playing else "paused")
            title = self._title(index)
            self._set(title=title if len(title) <= 10 else title[:9]+"…", hint="正在播放" if state.playing else "已暂停",
                      play="暂停" if state.playing else "继续", playing=state.playing,
                      seekable=state.duration > 0, duration=_clock(state.duration))
        self.update(0)

    def change(self, direction: int) -> None:
        if not self._available:
            return
        pos = self._available.index(self._index) if self._index is not None else (-1 if direction > 0 else 0)
        index = self._available[(pos+direction) % len(self._available)]
        self.toggle(index, restart=True)

    def toggle_loop(self) -> None:
        self._loop = not self._loop
        self._audio.set_preview_loop(self._loop)
        self._set(loop="单曲循环" if self._loop else "单曲播放")

    def stop(self, *, ended: bool = False) -> None:
        if not self._active or self._index is None:
            return
        self._audio.stop_preview()
        self._active = False
        self.playlist.update_row(self._index, status="idle")
        self._set(playing=False, play="重播", hint="播放完毕" if ended else "已停止",
                  seekable=False, progress=0., position="00:00")

    def update(self, dt: float) -> None:
        if self._active:
            state = self._audio.preview_state()
            if state is None:
                self.stop(ended=True)
            else:
                seek = self.ui.capture
                if isinstance(seek, SeekBar):
                    self._set(position=_clock(seek.current*state.duration))
                else:
                    self._set(position=_clock(state.position),
                              progress=state.position/state.duration if state.duration else 0.)
        self.ui.update(dt)

    def _volume(self, event: UIEvent) -> None:
        if isinstance(event.value, (int, float)):
            if self.on_volume:
                self.on_volume(event.value)
            else:
                self._audio.set_volume("bgm", event.value)
            self._volume_dirty = True
            self._set(volume=event.value)

    def _save_volume(self) -> None:
        if self._volume_dirty and self.save_volume:
            self.save_volume()
        self._volume_dirty = False

    def cancel_drag(self) -> None:
        if isinstance(self.ui.capture, SeekBar):
            self._values.pop("progress", None)
        self.ui.cancel_drag()
        self._save_volume()

    def release(self) -> None:
        capture = self.ui.capture
        self.cancel_drag()
        if isinstance(capture, SeekBar) and self._active:
            if not self._audio.seek_preview(capture.current):
                self._set(hint="当前音源无法定位")
            self.update(0)

    def handle_click(self, x: float, y: float) -> bool:
        return self.ui.press(x, self._canvas.height-y)

    def handle_scroll(self, dy: float, x: float, y: float) -> None:
        if not self.ui.scroll(x, self._canvas.height-y, dy):
            self.playlist.scroll_to(self.playlist.offset-dy*self.playlist.step)

    def handle_key(self, symbol: int, shift: bool = False) -> None:
        if symbol == key.SPACE:
            self.toggle()
        elif symbol in (key.LEFT, key.RIGHT):
            self.change(1 if symbol == key.RIGHT else -1)
        elif symbol in (key.TAB, key.UP, key.DOWN):
            self.ui.step(-1 if symbol == key.UP or (symbol == key.TAB and shift) else 1, wrap=True)
        elif symbol in (key.ENTER, key.NUM_ENTER):
            if self.ui.focus:
                self.ui.activate()
            else:
                self.toggle()
        elif symbol in (key.PAGEUP, key.PAGEDOWN):
            view = self.playlist
            view.scroll_to(view.offset + view.bounds.height*(1 if symbol == key.PAGEDOWN else -1))

    def hide(self, *, resume: bool = True) -> None:
        if not self.visible:
            return
        self.ui.hide()
        self._save_volume()
        self._active = False
        if resume:
            self._audio.end_preview()
        else:
            self._audio.stop_preview()
        self._values.clear()
