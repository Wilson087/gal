"""
Audio Manager — 三通道音频管理
===============================
BGM（循环）/ Voice（单次）/ SE（最多 8 同播）。

Source 由外部加载（ResourceManager），本模块只负责播放。

用法::

    from audio.audio_manager import AudioManager

    audio = AudioManager(event_bus=game.events)
    audio.play_bgm(bgm_source, volume=0.8, loop=True)
    audio.play_voice(voice_source, volume=1.0)
    audio.play_se(click_source, volume=0.6)
    audio.stop_bgm(fade_out=2.0)
    audio.pause_all()
    audio.resume_all()
"""

from __future__ import annotations

import logging
from math import isfinite
from typing import Any, NamedTuple, TYPE_CHECKING

import pyglet.media

if TYPE_CHECKING:
    from core.events import EventBus

logger = logging.getLogger(__name__)

# 事件名字符串 —— 如需提升为引擎级事件，可在 core.events.Event 枚举中新增别名
_EVT_BGM_START = "audio:bgm_start"
_EVT_BGM_END = "audio:bgm_end"
_EVT_VOICE_END = "audio:voice_end"


class PreviewState(NamedTuple):
    position: float
    duration: float
    playing: bool


class AudioManager:
    """三通道音频管理器。

    - **BGM**：双播放器，默认循环。支持交叉淡化。
    - **Voice**：单播放器，新语音自动打断旧语音。
    - **SE**：池化（默认 8 个播放器），轮转复用。
      SE 为低优先级，可能被新音效打断；重要信息勿通过 SE 传达。
    """

    SE_POOL_SIZE: int = 8

    def __init__(self, event_bus: EventBus | None = None) -> None:
        self._event_bus: EventBus | None = event_bus

        # ── 设备检测 ──────────────────────────────────────
        self._audio_available: bool = self._detect_audio()

        # ── 播放器 ────────────────────────────────────────
        self._bgm_player: pyglet.media.Player | None = None
        self._outgoing: pyglet.media.Player | None = None
        self._gain: dict[pyglet.media.Player, float] = {}
        self._mix = 1.0
        self._outgoing_mix = 1.0
        self._crossfading = False
        self._preview: pyglet.media.Player | None = None
        self._stage: pyglet.media.Player | None = None
        self._stage_paused = False
        self._suspended_bgm: set[pyglet.media.Player] = set()
        self._voice_player: pyglet.media.Player | None = None
        self._se_players: list[pyglet.media.Player] = []
        self._se_index: int = 0

        if self._audio_available:
            self._bgm_player = pyglet.media.Player()
            self._outgoing = pyglet.media.Player()
            self._voice_player = pyglet.media.Player()
            self._se_players = [
                pyglet.media.Player() for _ in range(self.SE_POOL_SIZE)
            ]
            self._setup_eos_handlers()
        else:
            logger.warning("音频设备不可用 —— 所有 play_* 方法静默跳过")

        # ── 音量 ──────────────────────────────────────────
        self._volumes: dict[str, float] = {
            "master": 1.0, "bgm": 1.0, "voice": 1.0, "se": 1.0,
        }

        # ── 淡出状态 ──────────────────────────────────────
        self._fade_active: bool = False
        self._fade_start_mix: float = 0.0
        self._fade_elapsed: float = 0.0
        self._fade_duration: float = 0.0

        # ── pause/resume 状态追踪 ─────────────────────────
        # pause_all 时记录当时正在播放的 player，resume_all 只恢复这些
        self._paused_players: set[pyglet.media.Player] = set()
        self._paused = False

        logger.info("AudioManager 已初始化: available=%s", self._audio_available)

    # ── BGM ───────────────────────────────────────────────

    def play_bgm(
        self, source: pyglet.media.Source, volume: float = 0.8, loop: bool = True, *, crossfade: float = 0.0,
    ) -> bool:
        """播放或替换 BGM，返回是否成功。

        Args:
            source: 已加载的音频 Source。
            volume: 播放音量 [0.0, 1.0]。
            loop: 是否循环播放。
            crossfade: 与上一首交叉淡化的秒数，默认立即替换。
        """
        if not self._audio_available or self._bgm_player is None:
            return False

        try:
            old = self._bgm_player
            player = self._outgoing
            if player is None:
                return False
            self._clear(player)
            blend = crossfade > 0 and old.source is not None and old.playing
            initial = 0.0 if blend else 1.0
            player.loop = loop
            self._gain[player] = max(0.0, min(1.0, volume))
            self._apply(player, "bgm", initial)
            player.queue(source)
            player.play()
            self._cancel_fade()
            self._outgoing_mix = self._mix
            self._mix = initial
            self._crossfading = blend
            self._bgm_player, self._outgoing = player, old
            if self._crossfading:
                self._fade_elapsed = 0.0
                self._fade_duration = crossfade
                self._fade_active = True
                pyglet.clock.schedule_interval(self._fade_step, 1 / 60)
            else:
                self._clear(old)
            self._emit(_EVT_BGM_START, channel="bgm")
            logger.debug("BGM 播放: loop=%s vol=%.2f", loop, volume)
            return True
        except Exception:
            logger.error("BGM 播放失败", exc_info=True)
            return False

    def bgm_position(self) -> float:
        p = self._bgm_player
        return p.time if p is not None and p.source is not None else 0.

    def restore_bgm_position(self, seconds: float) -> None:
        p = self._bgm_player
        if p is not None and p.source is not None and seconds > 0:
            try:
                p.seek(seconds)
            except Exception:
                logger.warning("配乐无法定位，改从头播放", exc_info=True)
                p.play()

    def music_progress(self) -> float | None:
        player = self._bgm_player
        if player is None or player.source is None:
            return None
        duration = player.source.duration
        return min(1.0, player.time / duration) if duration else 0.0

    def stop_bgm(self, fade_out: float = 0.0) -> None:
        """停止 BGM，可选淡出。

        Args:
            fade_out: 淡出时长（秒）。0 表示立即停止。
        """
        if not self._audio_available or self._bgm_player is None:
            return

        try:
            self._cancel_fade()
            if self._outgoing is not None:
                self._clear(self._outgoing)
            self._crossfading = False
            if fade_out <= 0.0:
                self._clear(self._bgm_player)
                self._emit(_EVT_BGM_END, channel="bgm", reason="stop")
                logger.debug("BGM 立即停止")
            else:
                self._start_fade_out(fade_out)
        except Exception:
            logger.error("BGM 停止失败", exc_info=True)

    # ── 音乐鉴赏 ──────────────────────────────────────────

    def play_preview(self, source: pyglet.media.Source, *, loop: bool = False) -> bool:
        """新流启动成功后才替换试听。保留原 BGM 的解码游标及交叉淡化状态。"""
        if not self._audio_available or self._paused:
            return False
        candidate = None
        try:
            candidate = pyglet.media.Player()
            candidate.loop = loop
            candidate.volume = 0.
            candidate.queue(source)
            candidate.play()
        except Exception:
            logger.warning("音乐试听启动失败", exc_info=True)
            if candidate is not None:
                candidate.delete()
            return False
        for deck in (self._bgm_player, self._outgoing):
            if deck is not None and deck.source is not None and deck.playing:
                deck.pause()
                self._suspended_bgm.add(deck)
        self.stop_preview()
        self._preview = candidate
        self._gain[candidate] = .7
        self._apply(candidate, "bgm")
        return True

    def preview_state(self) -> PreviewState | None:
        p = self._preview
        if p is None or p.source is None:
            return None
        duration = p.source.duration or 0.
        return PreviewState(min(p.time, duration) if duration else p.time, duration, p.playing)

    def toggle_preview(self) -> bool:
        p = self._preview
        if p is None or p.source is None or self._paused:
            return False
        try:
            if p.playing:
                p.pause()
            else:
                p.play()
            return True
        except Exception:
            logger.warning("试听暂停或恢复失败", exc_info=True)
            return False

    def seek_preview(self, fraction: float) -> bool:
        if not isfinite(fraction):
            return False
        p = self._preview
        state = self.preview_state()
        if p is None or not state or state.duration <= 0:
            return False
        try:
            p.seek(state.duration * max(0., min(1., fraction)))
            return True
        except Exception:
            logger.warning("试听定位失败", exc_info=True)
            return False

    def set_preview_loop(self, loop: bool) -> None:
        if self._preview is not None:
            self._preview.loop = loop

    def stop_preview(self) -> None:
        """清理独立试听流，留在鉴赏页时不提前恢复剧情配乐。"""
        p, self._preview = self._preview, None
        if p is not None:
            self._paused_players.discard(p)
            self._gain.pop(p, None)
            p.pause()
            p.delete()

    def end_preview(self) -> None:
        """只恢复被本次试听暂停的播放器。"""
        self.stop_preview()
        for deck in self._suspended_bgm:
            if deck.source is not None:
                if self._paused:
                    self._paused_players.add(deck)
                else:
                    deck.play()
        self._suspended_bgm.clear()

    # ── Voice ─────────────────────────────────────────────

    def play_voice(self, source: pyglet.media.Source, volume: float = 1.0) -> None:
        """播放语音，自动打断上一句。

        Args:
            source: 已加载的音频 Source。
            volume: 播放音量 [0.0, 1.0]。
        """
        if not self._audio_available or self._voice_player is None:
            return

        try:
            player = self._voice_player
            self._clear(player)
            self._gain[player] = max(0.0, min(1.0, volume))
            self._apply(player, "voice")
            player.queue(source)
            player.play()
            logger.debug("Voice 播放: vol=%.2f", volume)
        except Exception:
            logger.error("Voice 播放失败", exc_info=True)

    # ── SE ────────────────────────────────────────────────

    def play_se(self, source: pyglet.media.Source, volume: float = 0.6) -> None:
        """播放音效，轮转复用 SE 播放器池。

        SE 为低优先级，短时间内密集调用时新音效可能覆盖未播完的旧音效。
        重要信息（如剧情提示）不应通过 SE 传达。

        Args:
            source: 已加载的音频 Source。
            volume: 播放音量 [0.0, 1.0]。
        """
        if not self._audio_available or not self._se_players:
            return

        try:
            player = self._se_players[self._se_index]
            self._se_index = (self._se_index + 1) % self.SE_POOL_SIZE

            self._clear(player)
            self._gain[player] = max(0.0, min(1.0, volume))
            self._apply(player, "se")
            player.queue(source)
            player.play()
        except Exception:
            logger.error("SE 播放失败", exc_info=True)

    def stop_stage(self) -> None:
        player, self._stage = self._stage, None
        self._stage_paused = False
        if player is not None:
            self._gain.pop(player, None)
            self._paused_players.discard(player)
            player.pause()
            player.delete()

    def play_stage(self, source: pyglet.media.Source) -> None:
        """跟随舞台暂停的一次性拟音，独立于菜单音效池。"""
        self.stop_stage()
        if not self._audio_available:
            return
        try:
            self._stage = pyglet.media.Player()
            self._gain[self._stage] = .8
            self._apply(self._stage, "se")
            self._stage.queue(source)
            self._stage.play()
        except Exception:
            logger.warning("演出音效播放失败", exc_info=True)
            self.stop_stage()

    def pause_stage(self, paused: bool) -> None:
        p = self._stage
        if p is None or p.source is None or self._paused:
            return
        if paused and p.playing:
            p.pause()
            self._stage_paused = True
        elif not paused and self._stage_paused:
            self._stage_paused = False
            p.play()

    # ── 音量 ──────────────────────────────────────────────

    def set_volume(self, channel: str, volume: float) -> None:
        """设置通道基准音量。

        Args:
            channel: ``"master"`` / ``"bgm"`` / ``"voice"`` / ``"se"``。
            volume: 音量 [0.0, 1.0]。

        Raises:
            ValueError: 无效通道名。
        """
        if channel not in self._volumes:
            raise ValueError(f"无效音频通道: {channel!r}，可选: master / bgm / voice / se")

        volume = max(0.0, min(1.0, volume))
        self._volumes[channel] = volume

        if self._bgm_player is not None:
            self._apply(self._bgm_player, "bgm", self._mix)
        if self._preview is not None:
            self._apply(self._preview, "bgm")
        if self._crossfading and self._outgoing is not None:
            self._apply(self._outgoing, "bgm", self._outgoing_mix * (1 - self._mix))
        if self._voice_player is not None:
            self._apply(self._voice_player, "voice")
        if self._stage is not None:
            self._apply(self._stage, "se")
        for player in self._se_players:
            self._apply(player, "se")

    def get_volume(self, channel: str) -> float:
        return self._volumes[channel]

    def _apply(self, player: pyglet.media.Player, channel: str, mix: float = 1.0) -> None:
        player.volume = self._volumes["master"] * self._volumes[channel] * self._gain.get(player, 1.0) * mix

    def _clear(self, player: pyglet.media.Player) -> None:
        self._paused_players.discard(player)
        self._suspended_bgm.discard(player)
        player.pause()
        if player.source is not None:
            player.next_source()

    def stop_voice(self) -> None:
        if self._voice_player is not None:
            self._clear(self._voice_player)

    def shutdown(self) -> None:
        self._cancel_fade()
        self.stop_preview()
        self.stop_stage()
        self._suspended_bgm.clear()
        for player in self._iter_players():
            self._clear(player)
            player.delete()
        self._paused_players.clear()
        self._gain.clear()
        self._audio_available = False

    # ── 全局控制 ──────────────────────────────────────────

    def pause_all(self) -> None:
        """暂停所有播放器，记录状态供 resume_all 恢复。"""
        if not self._audio_available:
            return

        self._paused = True
        for player in self._iter_players():
            if player.playing and player not in self._paused_players:
                self._paused_players.add(player)
                player.pause()

        logger.debug("全体暂停: %d 个播放器", len(self._paused_players))

    def resume_all(self) -> None:
        """恢复 pause_all 暂停的播放器。"""
        if not self._audio_available:
            return

        self._paused = False
        count = 0
        for player in list(self._paused_players):
            try:
                player.play()
                count += 1
            except Exception:
                logger.warning("恢复播放失败", exc_info=True)
        self._paused_players.clear()

        logger.debug("全体恢复: %d 个播放器", count)

    # ── 淡出内部实现 ─────────────────────────────────────

    def _start_fade_out(self, duration: float) -> None:
        """开始 BGM 平滑淡出。"""
        if self._bgm_player is None:
            return

        # 取消旧淡出
        self._cancel_fade()

        assert isinstance(self._bgm_player.volume, float) # 注意：遇到第三方库注解不全的，先用断言，实在不行才用忽略

        self._fade_start_mix = self._mix
        self._fade_elapsed = 0.0
        self._fade_duration = duration
        self._fade_active = True
        pyglet.clock.schedule_interval(self._fade_step, 0.05)
        logger.debug("BGM 淡出开始: duration=%.2f from_vol=%.2f", duration, self._fade_start_mix)

    def _fade_step(self, dt: float) -> None:
        """淡出的一步（由 clock 每 50ms 调用）。"""
        if self._bgm_player is None or self._fade_duration <= 0:
            self._cancel_fade()
            return

        if self._paused or self._suspended_bgm:
            return
        self._fade_elapsed += dt
        t = min(self._fade_elapsed / self._fade_duration, 1.0)
        self._mix = t if self._crossfading else self._fade_start_mix * (1.0 - t)
        self._apply(self._bgm_player, "bgm", self._mix)
        if self._crossfading and self._outgoing is not None:
            self._apply(self._outgoing, "bgm", self._outgoing_mix * (1 - t))
        if t >= 1.0:
            self._cancel_fade()
            if self._crossfading and self._outgoing is not None:
                self._clear(self._outgoing)
                self._crossfading = False
            else:
                self._clear(self._bgm_player)
                self._emit(_EVT_BGM_END, channel="bgm", reason="fade_out")

    def _cancel_fade(self) -> None:
        """取消进行中的淡出定时器。"""
        if self._fade_active:
            pyglet.clock.unschedule(self._fade_step)
            self._fade_active = False

    # ── EOS 回调 ──────────────────────────────────────────

    def _setup_eos_handlers(self) -> None:
        """注册 on_eos 回调以便发布事件。"""
        # 监听器返回 None，让 pyglet 继续执行默认循环和队列推进。
        def listen(player: pyglet.media.Player) -> None:
            def on_eos() -> None:
                if player is self._bgm_player and not player.loop:
                    self._cancel_fade()
                    if self._outgoing is not None:
                        self._clear(self._outgoing)
                    self._crossfading = False
                    self._emit(_EVT_BGM_END, channel="bgm", reason="eos")

            player.push_handlers(on_eos=on_eos)

        for player in (self._bgm_player, self._outgoing):
            if player is not None:
                listen(player)
        if self._voice_player is not None:
            self._voice_player.push_handlers(
                on_eos=lambda: self._emit(_EVT_VOICE_END, channel="voice")
            )

    # ── 设备检测 ──────────────────────────────────────────

    @staticmethod
    def _detect_audio() -> bool:
        """探测音频设备是否可用。"""
        try:
            p = pyglet.media.Player()
            p.delete()
            return True
        except Exception:
            return False

    # ── 内部工具 ──────────────────────────────────────────

    def _iter_players(self) -> list[pyglet.media.Player]:
        """返回所有播放器的扁平列表。"""
        players: list[pyglet.media.Player] = []
        if self._bgm_player is not None:
            players.append(self._bgm_player)
        if self._outgoing is not None:
            players.append(self._outgoing)
        if self._voice_player is not None:
            players.append(self._voice_player)
        if self._preview is not None:
            players.append(self._preview)
        if self._stage is not None:
            players.append(self._stage)
        players.extend(self._se_players)
        return players

    def _emit(self, event: str, **kwargs: Any) -> None:
        """通过事件总线发布事件（若已注入）。

        如需将 audio:* 事件提升为引擎级事件，
        可在 core.events.Event 枚举中新增别名。
        """
        if self._event_bus is not None:
            self._event_bus.emit(event, **kwargs)
