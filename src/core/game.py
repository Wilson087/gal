"""
Game — 引擎中枢
================
持有所有子系统引用和事件总线，按 GameState 分发 update / draw / 输入。

子系统依赖关系（构造顺序 / Layer）
-----------------------------------
::

    Layer 0: flags / variable_bank  — 全局变量存储
    Layer 1: resource_manager       — 资源加载 / LRU 缓存
    Layer 2: audio                  — 依赖 resource_manager
    Layer 3: save_system            — 依赖 variable_bank
    Layer 4: script_executor        — 依赖 variable_bank
    Layer 10: layers + ui_manager   — 组合渲染 + UI
    附加:    cg_gallery             — CG 画廊
    附加:    music_room             — 音乐鉴赏
    附加:    character_viewer       — 立绘鉴赏
    附加:    main_menu              — 视觉主菜单
"""

from __future__ import annotations

import logging
from copy import deepcopy
from dataclasses import replace
import json
from .state import SaveData, CharEntry
from pathlib import Path
from typing import Any, Literal

import pyglet

from config import AppConfig
from systems.preferences import Preferences
from .events import EventBus, Event, GameState


logger = logging.getLogger(__name__)

class Game:
    """引擎中枢 —— 持有事件总线和所有子系统引用。

    Game 类是纯 Python，不依赖 pyglet 渲染上下文。
    所有渲染 / 输入由 main.py 的 GameWindow 转发。
    按 GameState 状态机分发 update / draw / 输入。
    """

    def __init__(self, config: AppConfig) -> None:
        self.config: AppConfig = config
        self.events: EventBus = EventBus()
        self._state: GameState = GameState.TITLE
        self._prev_state: GameState | None = None
        self._paused: bool = False
        self._window: Any = None

        # ── Layer 0 — 变量 / 旗标 ────────────────────────
        self.flags: dict[str, bool] = {}
        self._read_path = Path(config.save_path) / "read.json"
        self._read_ids: set[str] = set()
        self._rewinds: dict[int, SaveData] = {}
        try:
            read_ids = json.loads(self._read_path.read_text(encoding="utf8"))
            if isinstance(read_ids, list):
                self._read_ids.update(k for k in read_ids if isinstance(k, str))
        except (ValueError, OSError):
            pass
        self._progress = Path(config.save_path) / "unlocks.json"
        try:
            keys = json.loads(self._progress.read_text(encoding="utf-8"))
            if isinstance(keys, list):
                self.flags.update({k: True for k in keys if isinstance(k, str)})
        except FileNotFoundError:
            pass
        except (ValueError, OSError):
            logger.warning("读取鉴赏记录失败")
        self.fast_forward = False
        self.skip_held = False
        self._skip_time = 0.0
        self._scene_id = self._track = ""
        self._poses: dict[str, CharEntry] = {}
        self._cues: dict[str, object] = {}
        self._line_stage: list[CharEntry] | None = None
        self._moves: dict[str, tuple[float, float, float, int]] = {}
        self._muted_until = 0
        self._fade_duration = .42
        self._resuming = False
        self.variable_bank: dict[str, object] = {}

        # ai 到低在干嘛，强耦合也写 Any
        # 全部 Any 注解也是气笑了
        # ai 你为了通过静态检查这样敷衍的写有意思吗？

        # ai 你s逼吧 把注释掉的又给弄回来
        # 为什么注释 还不是全 Any 一点用都没有

        # ai 你不许删掉这些注释 :(

        # ── 角色立绘追踪 ──────────────────────────────
        self._char_sprites: dict[str, Any] = {}

        logger.info(
            "Game 实例已创建: %dx%d, debug=%s",
            config.width, config.height, config.debug,
        )

    # ── 状态机 ──────────────────────────────────────────────

    @property
    def state(self) -> GameState:
        return self._state

    @state.setter
    def state(self, value: GameState) -> None:
        if value != self._state:
            logger.info("State: %s → %s", self._state.name, value.name)
            self._prev_state = self._state
            self._state = value

    @property
    def paused(self) -> bool:
        return self._paused

    @paused.setter
    def paused(self, value: bool) -> None:
        if value != self._paused:
            self._paused = value
            logger.debug("Game %s", "paused" if value else "resumed")

    # ── 初始化 ──────────────────────────────────────────────

    def init_subsystems(self, window: Any = None) -> None:
        """按依赖顺序创建并注册所有子系统。

        调用时机：GameWindow 构造完成后、pyglet.app.run() 之前。

        Args:
            window: pyglet.window.Window 实例（供 SettingsPanel 全屏切换）。
        """
        self._window = window
        # 延迟导入避免循环依赖
        from systems.resource import ResourceManager
        from audio.audio_manager import AudioManager
        from systems.save_system import SaveSystem
        from script.executor import ScriptExecutor
        from graphics.layer import LayerManager, Layer
        from graphics.ui import BackButton, UIManager
        from graphics.gallery import CGGallery, MusicRoom, CharacterViewer
        from graphics.main_menu import MainMenu
        from graphics.slots import StoryMenu
        from ui import load_extension

        register_ui = load_extension(self.config.ui_module)

        # ── Layer 1: 资源管理器 ──────────────────────────
        self.resource_manager: ResourceManager = ResourceManager(self.config.resource_root)
        self.register("resource_manager", self.resource_manager)
        try:
            self._cues = self.resource_manager.read_json("data/cues.json")
        except FileNotFoundError:
            pass
        except (ValueError, OSError):
            logger.warning("演出提示配置读取失败", exc_info=True)
        logger.info("Layer 1: ResourceManager 已初始化")

        # ── Layer 2: 音频 ────────────────────────────────
        self.audio: AudioManager = AudioManager(event_bus=self.events)
        self.register("audio", self.audio)
        logger.info("Layer 2: AudioManager 已初始化")

        # ── Layer 3: 存档 ────────────────────────────────
        self.save_system: SaveSystem = SaveSystem(save_root=self.config.save_path)
        self.quick_saves = SaveSystem(save_root=Path(self.config.save_path) / "quick")
        self.register("save_system", self.save_system)
        logger.info("Layer 3: SaveSystem 已初始化")

        # ── Layer 4: 脚本执行器 ──────────────────────────
        self.script_executor: ScriptExecutor = ScriptExecutor(self, resources=self.resource_manager)
        self.register("script_executor", self.script_executor)
        logger.info("Layer 4: ScriptExecutor 已初始化")

        # ── Layer 10: 图层管理器 + UI ────────────────────
        self.layers: LayerManager = LayerManager(self.config.width, self.config.height)
        self.register("layers", self.layers)
        from graphics.typography import label
        self._notice = label("", x=self.config.width // 2, y=self.config.height - 50,
                             anchor_x="center", anchor_y="center", font_name="Microsoft YaHei",
                             font_size=14, weight="bold")
        self._notice_bg = pyglet.shapes.RoundedRectangle(
            self.config.width // 2 - 175, self.config.height - 72, 350, 44, 20, color=(49, 70, 103))
        self._notice_time = 0.0
        self.back_button = BackButton(self.config.width, self.config.height)
        self.story_menu = StoryMenu(self.layers.batch, self.save_system, self._story_action,
                                    self.config.width, self.config.height)
        self.events.on("story_menu", self.open_story_menu)
        self._scene_fade = pyglet.shapes.Rectangle(
            0, 0, self.config.width, self.config.height, color=(255, 249, 250),
            batch=self.layers.batch, group=pyglet.graphics.Group(order=10))
        self._scene_fade.opacity = 0
        self._fade_remaining = 0.0

        self.ui_manager: UIManager = UIManager(
            batch=self.layers.batch,
            ui_group=self.layers.get_group(Layer.UI),
            width=self.config.width,
            height=self.config.height,
            event_bus=self.events,
            audio_manager=self.audio,
            window=window,
            font_name="Microsoft YaHei",
        )
        self.ui_manager.settings.preview_speaker = self.config.preview_speaker
        self.ui_manager.settings.preview_text = self.config.preview_text
        self.register("ui_manager", self.ui_manager)
        logger.info("Layer 10: LayerManager + UIManager 已初始化")

        # ── 鉴赏模式 ─────────────────────────────────────
        self.cg_gallery: CGGallery = CGGallery(
            batch=self.layers.batch,
            ui_group=self.layers.get_group(Layer.UI),
            width=self.config.width,
            height=self.config.height,
            resource_manager=self.resource_manager,
            flags=self.flags,
            config_path=self.config.gallery_data,
            event_bus=self.events,
        )
        self.cg_gallery.configure(self.resource_manager, self.config.cg_layout, register_ui)
        self.cg_gallery.load_config()
        self.register("cg_gallery", self.cg_gallery)

        self.music_room: MusicRoom = MusicRoom(
            batch=self.layers.batch,
            ui_group=self.layers.get_group(Layer.UI),
            width=self.config.width,
            height=self.config.height,
            resource_manager=self.resource_manager,
            audio_manager=self.audio,
            flags=self.flags,
            config_path=self.config.music_data,
        )
        self.music_room.configure(self.resource_manager, self.config.music_layout, register_ui)
        self.music_room.on_volume = self.ui_manager.settings.set_bgm_volume
        self.music_room.save_volume = lambda: self.ui_manager.settings.preferences.save()
        self.music_room.load_config()
        self.register("music_room", self.music_room)

        self.character_viewer: CharacterViewer = CharacterViewer(
            batch=self.layers.batch,
            ui_group=self.layers.get_group(Layer.UI),
            width=self.config.width,
            height=self.config.height,
            resource_manager=self.resource_manager,
            config_path=self.config.character_data,
        )
        self.character_viewer.configure(self.resource_manager, self.config.characters_layout, register_ui)
        self.character_viewer.load_config()
        self._portrait_files = self.character_viewer.portraits
        self.register("character_viewer", self.character_viewer)

        # ── 主菜单 ───────────────────────────────────────
        self.main_menu: MainMenu = MainMenu(
            story_title=self.config.story_title, subtitle=self.config.story_subtitle,
            backgrounds=self.config.title_backgrounds, layout=self.config.title_layout,
            register=register_ui,
            batch=self.layers.batch,
            ui_group=self.layers.get_group(Layer.UI),
            width=self.config.width,
            height=self.config.height,
            resource_manager=self.resource_manager,
            event_bus=self.events,
        )
        self.ui_manager.dialog.on_mark = self._mark
        self.ui_manager.dialog.on_settle = self._settle
        self.ui_manager.dialog.on_read = self._mark_read
        self.ui_manager.dialog.configure(
            self.resource_manager, self.config.dialogue_layout, register_ui)
        self.ui_manager.choice.configure(
            self.resource_manager, self.config.choices_layout, register_ui)
        self.ui_manager.backlog.can_rewind = self._rewinds.__contains__
        self.ui_manager.backlog.on_rewind = self._preview_rewind
        self.ui_manager.backlog.configure(
            self.resource_manager, self.config.backlog_layout, register_ui)
        self.ui_manager.settings.configure(
            self.resource_manager, self.config.settings_layout, register_ui)
        self.story_menu.configure(self.resource_manager, self.config.slots_layout,
                                  self.config.confirm_layout, register_ui)
        self.register("main_menu", self.main_menu)
        logger.info("MainMenu 已初始化")

        # ── 事件订阅 ─────────────────────────────────────
        self.events.on(Event.KEY_PRESS, self._on_key)
        self.events.on("scroll", self._on_scroll)
        self.events.on("choice", self._on_choice)
        self.events.on("choice_selected", self._on_choice_selected)
        self.events.on(Event.SCENE_END, self._on_scene_end)
        self.events.on("menu_select", self._on_menu_select)
        # 剧本驱动的事件
        self.events.on("scene_start", self._on_scene_start)
        self.events.on("dialogue", self._on_dialogue)
        self.events.on("audio:bgm", self._on_bgm)
        self.events.on("audio:se", self._on_se)
        self.events.on("show", self._on_show)
        self.events.on("pose", self._on_pose)
        self.events.on("hide", self._on_hide)
        self.events.on(Event.DIALOGUE_NEXT, self.script_executor.on_dialogue_next)

        logger.info("所有子系统初始化完成")
        # 接线：设置面板 → 主菜单遮罩透明度
        if self.ui_manager is not None and self.ui_manager.settings is not None:
            self.ui_manager.settings.set_overlay_callback(
                self.main_menu.set_overlay_opacity
            )
            self.ui_manager.settings.set_on_hide_callback(
                lambda: self._show_main_menu() if self.state == GameState.TITLE else None
            )
            self.ui_manager.settings.apply_preferences(
                Preferences(Path(self.config.save_path) / "preferences.json")
            )
        self.story_menu.confirmations = self.ui_manager.settings.preferences.confirm
        self._show_main_menu()

    def notify(self, message: str) -> None:
        self._notice.text = message
        self._notice_time = 1.6

    def _mark_read(self) -> None:
        identity = self.script_executor.dialogue_id
        if identity:
            self._read_ids.add(identity)

    def _save_read(self) -> None:
        if self._read_ids:
            try:
                tmp = self._read_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(sorted(self._read_ids)), encoding="utf8")
                tmp.replace(self._read_path)
            except OSError:
                logger.warning("无法保存已读记录")

    def _unread_stop(self) -> bool:
        return (self.ui_manager.settings.preferences.read_only_skip
                and self.script_executor.dialogue_id not in self._read_ids)

    def start_skip(self, *, held: bool) -> None:
        if self._unread_stop():
            self.notify("已到未读对白")
            return
        self.skip_held = held
        self._skip_time = 0
        self.fast_forward = True
        self.audio.stop_stage()
        self.ui_manager.dialog.delay = 0.
        self.ui_manager.dialog.set_auto(False)
        if not held:
            self.notify("快进中   ·   F7 停止")

    def replay_voice(self) -> None:
        voice = self.ui_manager.dialog.voice
        if not voice:
            self.notify("本句没有配音")
        elif not self._play_clip("voice", voice):
            self.notify("未找到本句语音文件")

    # ── 游戏循环 — 状态分发 ────────────────────────────────

    def update(self, dt: float) -> None:
        """推进游戏逻辑（60fps）。按当前 GameState 分发。

        Args:
            dt: delta 时间（秒）。
        """
        self._notice_time = max(0, self._notice_time - dt)
        self.audio.pause_stage(bool(self._paused or self.story_menu.mode or
                                    self.ui_manager.settings.visible or self.ui_manager.backlog.visible))
        if self._paused:
            return
        if self.story_menu.mode:
            self.story_menu.ui.update(dt)
            return

        if self.ui_manager.settings.visible or self.ui_manager.backlog.visible:
            self.ui_manager.update(dt)
            return
        if self._fade_remaining > 0:
            self._fade_remaining = max(0.0, self._fade_remaining - dt)
            self._scene_fade.opacity = round(255 * (self._fade_remaining / self._fade_duration) ** 2)
        if self._state == GameState.NOVEL:
            self.script_executor.update()
            if self.fast_forward and self.ui_manager.dialog.visible and not self.ui_manager.choice.visible:
                self._skip_time += dt
                if self._skip_time >= 1 / self.ui_manager.settings.preferences.values["skip_rate"] and self.script_executor.checkpoint is not None:
                    self.ui_manager.dialog.finish(last_page=True)
                    self.script_executor.on_dialogue_next()
                    self._skip_time = 0
            dialog = self.ui_manager.dialog
            if dialog.skipping != self.fast_forward:
                dialog.skipping = self.fast_forward
                dialog.ui.set_value("auto_label", dialog.auto_label)
            self.layers.update(dt)
            self.ui_manager.update(dt)
        elif self._state == GameState.TITLE:
            self.layers.update(dt)
            self.main_menu.update(dt)
        elif self._state == GameState.CG_GALLERY:
            self.cg_gallery.update(dt)
        elif self._state == GameState.MUSIC_ROOM:
            self.music_room.update(dt)
        elif self._state == GameState.CHARACTER_VIEWER:
            self.character_viewer.update(dt)

        self.events.emit(Event.UPDATE, dt=dt)

    def draw(self) -> None:
        """渲染一帧。按当前 GameState 分发绘制顺序。"""
        if self._state in (GameState.NOVEL, GameState.TITLE):
            self.layers.draw()
        else:
            # 鉴赏模式：绘制 Batch 中的 UI 元素
            self.layers.batch.draw()
            if self._state == GameState.CHARACTER_VIEWER:
                self.character_viewer.draw()

        self.events.emit(Event.DRAW)
        if (self._notice_time and not self.story_menu.mode and not self.ui_manager.settings.visible
                and not self.ui_manager.backlog.visible):
            self._notice_bg.draw()
            self._notice.draw()
        caption = self._back_caption()
        if caption:
            self.back_button.draw(caption)

    def _back_caption(self) -> str:
        if self.story_menu.mode or self.ui_manager.settings.visible or self.ui_manager.backlog.visible:
            return "返回   Esc"
        if self._state in (GameState.TITLE, GameState.NOVEL):
            return ""
        return "返回   Esc"

    # ── 输入分发 ────────────────────────────────────────────

    def handle_escape(self) -> bool:
        """Esc、右键和返回按钮只处理最上层。标题页退出需要确认。"""
        if self.story_menu.mode:
            self.story_menu.back()
            return True
        if self.ui_manager.settings.visible:
            self.ui_manager.settings.hide()
            return True
        if self.ui_manager.backlog.visible:
            self.ui_manager.backlog.hide()
            return True
        if self.ui_manager.restore_dialog():
            return True
        if self._state == GameState.NOVEL:
            self.fast_forward = False
            self.ui_manager.show_story_settings()
            return True
        if self._state == GameState.CG_GALLERY and not self.cg_gallery.handle_exit():
            return True
        if self._state in (GameState.CG_GALLERY, GameState.MUSIC_ROOM,
                            GameState.CHARACTER_VIEWER):
            self._return_to_previous()
            return True
        if self._state == GameState.TITLE:
            self.open_story_menu("quit")
            return True
        return False

    def on_click(self, x: int, y: int) -> None:
        """鼠标点击 — 按状态分发。"""
        if self._back_caption() and self.back_button.contains(x, y):
            self.handle_escape()
            return
        if self.story_menu.mode:
            self.story_menu.click(x, y, self.state == GameState.NOVEL)
            return
        if self._state == GameState.NOVEL:
            self.fast_forward = False
            self.events.emit(Event.CLICK, x=x, y=y)
        elif self._state == GameState.TITLE:
            # 设置面板打开时，点击由 UIManager 路由到 settings
            if self.ui_manager is not None and getattr(self.ui_manager.settings, "visible", False):
                self.events.emit(Event.CLICK, x=x, y=y)
            elif self.main_menu is not None:
                self.main_menu.handle_click(x, y)
        elif self._state == GameState.CG_GALLERY:
            self.cg_gallery.handle_click(x, y)
        elif self._state == GameState.MUSIC_ROOM:
            self.music_room.handle_click(x, y)
        elif self._state == GameState.CHARACTER_VIEWER:
            self.character_viewer.handle_click(x, y)

    def handle_mouse_motion(self, x: int, y: int) -> None:
        """鼠标移动 — 按状态分发（由 GameWindow 直接调用，不走 EventBus）。"""
        self.back_button.motion(x, y)
        if self.story_menu.mode:
            self.story_menu.motion(x, y)
            return
        if self.ui_manager.settings.visible:
            self.ui_manager.settings.motion(x, y)
            return
        if self._state == GameState.NOVEL:
            if self.ui_manager is not None:
                self.ui_manager.handle_mouse_motion(x, y)
        elif self._state == GameState.TITLE:
            if self.main_menu is not None:
                self.main_menu.handle_mouse_motion(x, y)
        elif self._state == GameState.CG_GALLERY:
            self.cg_gallery.handle_mouse_motion(x, y)
        elif self._state == GameState.MUSIC_ROOM:
            self.music_room.handle_mouse_motion(x, y)
        elif self._state == GameState.CHARACTER_VIEWER:
            self.character_viewer.handle_mouse_motion(x, y)

    def handle_mouse_drag(self, x: int, y: int, buttons: int = 0, modifiers: int = 0) -> None:
        """鼠标拖动 — 按状态分发。"""
        if self.story_menu.mode:
            self.story_menu.ui.drag(x, self.config.height-y)
            return
        if self._state in (GameState.CG_GALLERY, GameState.CHARACTER_VIEWER):
            gallery = self.cg_gallery if self._state == GameState.CG_GALLERY else self.character_viewer
            gallery.ui.drag(x, self.config.height-y)
            return
        if self._state == GameState.MUSIC_ROOM:
            self.music_room.ui.drag(x, self.config.height-y)
            return
        if self._state == GameState.TITLE and self.main_menu.ui.capture:
            self.main_menu.ui.drag(x, self.config.height-y)
            return
        if self._state in (GameState.NOVEL, GameState.TITLE):
            if self.ui_manager is not None:
                self.ui_manager.handle_mouse_drag(x, y)

    def handle_mouse_release(self, x: int, y: int) -> None:
        """鼠标释放 — 按状态分发。"""
        self.story_menu.ui.cancel_drag()
        self.main_menu.ui.cancel_drag()
        self.cg_gallery.ui.cancel_drag()
        self.character_viewer.ui.cancel_drag()
        if self._state == GameState.MUSIC_ROOM:
            self.music_room.release()
            return
        if self._state in (GameState.NOVEL, GameState.TITLE):
            if self.ui_manager is not None:
                self.ui_manager.handle_mouse_release(x, y)

    # ── 剧本事件处理 ────────────────────────────────────────

    def _on_scene_start(self, **kwargs: Any) -> None:
        """场景切换：清除旧立绘，加载并设置背景。"""
        scene_id = str(kwargs.get("scene_id", ""))
        if not scene_id or self.resource_manager is None or self.layers is None:
            return
        self.audio.stop_stage()
        self._moves.clear()
        self._line_stage = None
        self.ui_manager.dialog.marks = ()
        self.ui_manager.dialog.delay = 0.
        self._scene_id = scene_id
        self._poses.clear()
        # 清除上一场景的立绘
        for actor in self._char_sprites.values():
            self.layers.remove_sprite(actor)
        self._char_sprites.clear()
        # 尝试多个常见路径
        for path in (
            f"images/{scene_id}.png",
            f"images/bg/{scene_id}.png",
        ):
            img = self.resource_manager.get_image(path)
            if img is not None:
                self.layers.set_background(img)
                self._fade_duration = float(kwargs.get("fade", .42))
                self._fade_remaining = 0. if self.fast_forward else self._fade_duration
                self._scene_fade.opacity = 255 if self._fade_remaining else 0
                logger.info("场景背景已设置: %s", path)
                return
        logger.warning("场景背景未找到: %s", scene_id)

    def _stage_entries(self) -> list[CharEntry]:
        return [CharEntry(name, entry.pose, entry.position, actor.opacity, actor.snapshot())
                for name, entry in self._poses.items()
                if (actor := self._char_sprites.get(name)) is not None]

    def _settle(self) -> None:
        for name, (center, y, height, opacity) in self._moves.items():
            actor = self._char_sprites.get(name)
            if actor and actor.alive:
                scale = height / actor.sprite.image.height
                actor.scale_to(scale, 0)
                actor.set_position(center-actor.sprite.image.width*scale/2, y)
                actor.set_opacity(opacity)
        self._moves.clear()

    def _mark(self, name: str, instant: bool, muted: bool) -> float:
        cue = self._cues.get(name)
        if not isinstance(cue, dict):
            logger.warning("未知演出标记 %s", name)
            return 0.
        instant = instant or self.fast_forward
        sound = cue.get("sound")
        if isinstance(sound, str) and not instant and not muted:
            self._stage_sound(sound)
        char = str(cue.get("actor", ""))
        pose = cue.get("pose")
        if isinstance(pose, str):
            self._on_pose(char, pose)
        actor = self._char_sprites.get(char)
        duration = 0.
        if actor and any(k in cue for k in ("x", "y", "zoom", "opacity")):
            def number(key: str, default: float, low: float, high: float) -> float:
                value = cue.get(key)
                return min(high, max(low, value)) if isinstance(value, (float, int)) else default

            # 统一用底边中心定位，移动和推近共享同一条缓动曲线。
            img = actor.sprite.image
            base = min(1., self.config.height*.935/img.height)
            scale = base*number("zoom", actor.scale/base, .25, 2.)
            x = number("x", (actor.x+img.width*actor.scale/2)/self.config.width, 0., 1.)*self.config.width
            y = number("y", actor.y, -self.config.height, self.config.height)
            opacity = round(number("opacity", actor.opacity, 0., 255.))
            duration = 0. if instant else number("duration", .38, 0., 5.)
            self._moves[char] = (x, y, img.height*scale, opacity)
            actor.move_to(x-img.width*scale/2, y, duration)
            actor.scale_to(scale, duration)
            actor.fade_to(opacity, duration)
        if instant:
            return 0.
        delay = cue.get("delay", 0.)
        return max(duration, min(5., float(delay))) if isinstance(delay, (int, float)) else duration

    def _on_dialogue(self, **kwargs: Any) -> None:
        """对话事件：显示在 DialogBox。"""
        if self.ui_manager is None:
            return
        if self.fast_forward and self._unread_stop():
            self.fast_forward = self.skip_held = False
            self.notify("已到未读对白")
        speaker = str(kwargs.get("speaker", ""))
        text = str(kwargs.get("text", ""))
        voice = kwargs.get("voice")
        self._unlock(self.script_executor.flags)
        self.audio.stop_voice()
        if voice:
            self._play_clip("voice", voice)
        self._settle()
        marks = kwargs.get("marks", ())
        self._line_stage = self._stage_entries() if marks else None
        cue = self._cues.get(str(kwargs.get("cue", "")))
        label = ""
        delay = 0.
        if isinstance(cue, dict):
            label = str(cue.get("label", ""))
            if not self._resuming:
                quick = self.fast_forward
                seconds = cue.get("delay", 0.)
                if isinstance(seconds, (float, int)) and not quick:
                    delay = min(5., max(0., seconds))
                sound = cue.get("sound")
                if isinstance(sound, str) and not quick:
                    self._stage_sound(sound)
                actor = self._char_sprites.get(str(cue.get("actor", "")))
                x = cue.get("x")
                if actor and isinstance(x, (int, float)):
                    target = self.config.width*min(1., max(0., x))-actor.sprite.width/2
                    actor.move_to(target, actor.y, 0. if quick else .48)
        self._resuming = False
        self.ui_manager.dialog.show_text(speaker, text, voice, delay=delay, cue_label=label,
                                         marks=marks, muted_until=self._muted_until)
        self._muted_until = 0

    def _play_clip(self, channel: Literal["voice", "se"], name: str) -> bool:
        for ext in ("", ".ogg", ".wav", ".mp3"):
            source = self.resource_manager.get_audio(f"{channel}/{name}{ext}")
            if source is not None:
                if channel == "voice":
                    self.audio.play_voice(source)
                else:
                    self.audio.play_se(source)
                return True
        return False

    def _stage_sound(self, name: str) -> bool:
        source = self.resource_manager.get_audio(f"se/{name}.wav")
        if source is None:
            return False
        self.audio.play_stage(source)
        return True

    def _on_se(self, clip: str, take: str = "") -> None:
        if not self.fast_forward and not (take and self._stage_sound(take)):
            self._play_clip("se", clip)

    def _on_bgm(self, **kwargs: Any) -> None:
        """BGM 事件：加载并播放。"""
        track = str(kwargs.get("track", ""))
        if not track or self.audio is None or self.resource_manager is None:
            return
        if track == "静默":
            self._track = track
            self.audio.stop_bgm(fade_out=.65)
            return
        source = self._open_bgm(track)
        if source is not None and self.audio.play_bgm(source, volume=0.7, crossfade=0.5):
            self._track = track
            return
        logger.warning("BGM 未找到或无法播放: %s", track)

    def _open_bgm(self, track: str) -> pyglet.media.Source | None:
        for path in (f"bgm/{track}.ogg", f"bgm/{track}.mp3", f"bgm/{track}.wav", f"audio/{track}.ogg"):
            source = self.resource_manager.open_music(path)
            if source is not None:
                return source
        return None

    def _on_pose(self, char: str, pose: str) -> None:
        """只更换在场角色的差分，保持站位，避免读档时重复播放。"""
        entry = self._poses.get(char)
        actor = self._char_sprites.get(char)
        if entry is None or entry.pose == pose or actor is None or not actor.alive:
            return
        path = self._portrait_files.get((char, pose), f"images/{char}-{pose}.png")
        image = self.resource_manager.get_image(path)
        if image is None:
            logger.warning("差分不存在，保留当前姿态: %s", path)
            return
        actor.replace_image(image)
        entry.pose = pose

    def _on_show(self, **kwargs: Any) -> None:
        """角色立绘显示事件（ShowCommand → "show"）。"""
        if self.resource_manager is None or self.layers is None:
            return
        char = str(kwargs.get("char", ""))
        pose = str(kwargs.get("pose", ""))
        position = str(kwargs.get("position", "center"))
        if not char or not pose:
            return

        image_path = self._portrait_files.get((char, pose), f"images/{char}-{pose}.png")
        img = self.resource_manager.get_image(image_path)
        if img is None:
            logger.warning("立绘未找到: %s", image_path)
            return

        # 移除同角色旧立绘
        previous = self._poses.get(char)
        if char in self._char_sprites:
            self.layers.remove_sprite(self._char_sprites[char])

        from graphics.layer import Layer
        # 按 position 字符串计算 X 坐标（以精灵中心为基准）
        pos_lower = position.lower()
        if "left" in pos_lower:
            anchor_x = self.config.width * 0.25
        elif "right" in pos_lower:
            anchor_x = self.config.width * 0.75
        else:
            anchor_x = self.config.width * 0.5

        scale = min(1.0, self.config.height * .935 / img.height)
        x = int(anchor_x - img.width * scale / 2)
        self._poses[char] = CharEntry(char, pose, position)
        actor = self.layers.show_sprite(Layer.MID, img, (x, 0))
        actor.scale_to(scale, 0)
        if previous and previous.position == position and previous.pose != pose and not self.fast_forward:
            actor.set_opacity(210)
            actor.fade_to(255, .14)
        self._char_sprites[char] = actor
        logger.info("立绘已显示: %s (%s) at %s", char, pose, position)

    def _on_hide(self, **kwargs: Any) -> None:
        """角色立绘隐藏事件（HideCommand → "hide"）。"""
        if self.layers is None:
            return
        char = str(kwargs.get("char", ""))
        if not char:
            return
        if char in self._char_sprites:
            self._moves.pop(char, None)
            self._poses.pop(char, None)
            self.layers.remove_sprite(self._char_sprites.pop(char))
            logger.info("立绘已隐藏: %s", char)

    # ── 键盘 ────────────────────────────────────────────────

    def _on_key(self, **kwargs: Any) -> None:
        """键盘事件回调（订阅 KEY_PRESS）。ESC 由 GameWindow.handle_escape 处理。"""
        if self.ui_manager.settings.visible:
            return
        symbol = int(kwargs.get("symbol", 0))
        if self._state == GameState.TITLE and self.main_menu is not None:
            self.main_menu.handle_key(symbol)

    # ── 滚轮 ────────────────────────────────────────────────

    def _on_scroll(self, **kwargs: Any) -> None:
        """滚轮事件回调（订阅 "scroll"）。"""
        dy = float(kwargs.get("scroll_y", 0))
        if self._state == GameState.TITLE and not self.ui_manager.settings.visible:
            self.main_menu.ui.scroll(kwargs.get("x", 0), self.config.height-kwargs.get("y", 0), dy)
        elif self._state == GameState.CG_GALLERY:
            self.cg_gallery.handle_scroll(dy, kwargs.get("x", 0), kwargs.get("y", 0))
        elif self._state == GameState.CHARACTER_VIEWER:
            self.character_viewer.handle_scroll(dy, kwargs.get("x", 0), kwargs.get("y", 0))
        elif self._state == GameState.MUSIC_ROOM:
            self.music_room.handle_scroll(dy, kwargs.get("x", 0), kwargs.get("y", 0))

    # ── 选项处理 ────────────────────────────────────────────

    def _on_choice(self, **kwargs: Any) -> None:
        """选项出现回调（订阅 "choice" 事件）— 将脚本选项转发到 ChoiceMenu。"""
        options = kwargs.get("options", [])
        if not options or self.ui_manager is None:
            return

        # 游戏中：用索引作为 tag（脚本执行器按索引跳转）
        choices = [
            (opt.get("text", ""), i)
            for i, opt in enumerate(options)
        ]
        self._unlock(self.script_executor.flags)
        self._save_read()
        self.fast_forward = False
        self._settle()
        self._line_stage = None
        exe = self.script_executor
        if exe.checkpoint is not None:
            try:
                identity = exe.identity(exe.checkpoint)
            except ValueError:
                logger.warning("无效选择点，跳过本次回退快照", exc_info=True)
            else:
                # 历史是当前路径的追加序列，只记长度，避免每个快照复制整份历史。
                length = len(self.ui_manager.dialog.history_with_current())
                self._rewinds[length] = SaveData(
                    script_file=exe.filepath, line_index=exe.checkpoint, flags=exe.flags.copy(),
                    background_id=self._scene_id, characters_on_screen=self._stage_entries(),
                    bgm_file=self._track, extra_data=dict(identity=identity, checkpoint=True,
                        preview="分支选择", bgm_position=self.audio.bgm_position(),
                        variables=deepcopy(self.variable_bank)))
        self.ui_manager.choice.show(choices)

    def _on_choice_selected(self, **kwargs: Any) -> None:
        """游戏内选项分支（订阅 "choice_selected"）—— 交给脚本执行器。"""
        index = kwargs.get("index", -1)
        if index >= 0:
            if self.script_executor is not None:
                from script.commands import ChoiceCommand
                cmd = self.script_executor.current_command
                if isinstance(cmd, ChoiceCommand) and index < len(cmd.choices):
                    self.ui_manager.dialog.record_choice(cmd.choices[index][0])
                self.script_executor.on_choice_selected(index)
            else:
                logger.error("无法处理选项: script_executor 未初始化")

    def _on_menu_select(self, **kwargs: Any) -> None:
        """主菜单选择回调（订阅 "menu_select"）—— 按 tag 执行状态转换。"""
        tag = kwargs.get("tag", "")

        if self.config.menu_sound:
            self._play_clip("se", self.config.menu_sound)
        if tag == "new_game":
            self._start_new_game()
        elif tag == "load_game":
            self._show_load_menu()
        elif tag == "cg_gallery":
            self._enter_gallery_mode(GameState.CG_GALLERY)
        elif tag == "music_room":
            self._enter_gallery_mode(GameState.MUSIC_ROOM)
        elif tag == "character_viewer":
            self._enter_gallery_mode(GameState.CHARACTER_VIEWER)
        elif tag == "settings":
            if self.ui_manager is not None and self.ui_manager.settings is not None:
                self.main_menu.hide()
                self.ui_manager.settings.show()
        elif tag == "quit":
            self.handle_escape()

    def _on_scene_end(self, **kwargs: Any) -> None:
        """场景结束回调 — 返回标题画面。"""
        self._unlock(self.script_executor.flags)
        logger.info("场景结束，返回标题画面")
        self._return_to_title()
        if self.script_executor.flags.get("sora_second_clear"):
            self.main_menu.show_notice("穹篇第二封  ·  柠檬的余数")
        elif self.script_executor.flags.get("mio_second_clear"):
            self.main_menu.show_notice("澪篇第二封  ·  一人一边")
        elif self.script_executor.flags.get("sora_first_clear"):
            self.main_menu.show_notice("穹篇第一封  ·  续借一次")
        elif self.script_executor.flags.get("mio_first_clear"):
            self.main_menu.show_notice("澪篇第一封  ·  空白的那一轨")
        elif self.script_executor.flags.get("common_clear"):
            self.main_menu.show_notice("共通线已完成  ·  鉴赏内容已解锁")

    # ── 状态转换 ────────────────────────────────────────────

    def _start_new_game(self) -> None:
        """开始新游戏，加载配置指定的入口。"""
        if self.script_executor is None:
            logger.error("无法开始新游戏: script_executor 未初始化")
            return
        if self.main_menu is not None:
            self.main_menu.hide()
        self._rewinds.clear()
        self._char_sprites.clear()
        self.ui_manager.reset_story()
        self.variable_bank.clear()
        self._track = self._scene_id = ""
        self._resuming = False
        self._poses.clear()
        try:
            script_path = self.config.opening_script
            self.script_executor.load(script_path)
            self.script_executor.start()
            self.state = GameState.NOVEL
            logger.info("新游戏已开始: %s", script_path)
        except FileNotFoundError:
            self._show_main_menu()
            logger.error("脚本文件未找到，无法开始新游戏")
        except Exception:
            self._show_main_menu()
            logger.error("新游戏启动失败", exc_info=True)

    def _enter_gallery_mode(self, target: GameState) -> None:
        """进入鉴赏模式。"""
        if self._state == target:
            return
        if self.main_menu is not None:
            self.main_menu.hide()
        # 鉴赏页的半透明底板使用项目背景，不依赖已经卸载的标题组件。
        if self.state == GameState.TITLE:
            for path in self.config.title_backgrounds:
                image = self.resource_manager.get_image(path)
                if image is not None:
                    self.layers.set_background(image)
                    break
        self.state = target
        if target == GameState.CG_GALLERY and self.cg_gallery is not None:
            self.cg_gallery.show()
        elif target == GameState.MUSIC_ROOM and self.music_room is not None:
            self.music_room.show()
        elif target == GameState.CHARACTER_VIEWER and self.character_viewer is not None:
            self.character_viewer.show()

    def _return_to_previous(self) -> None:
        """从鉴赏模式 / 设置返回上一个状态。"""
        if self._state == GameState.CG_GALLERY and self.cg_gallery is not None:
            self.cg_gallery.hide()
        elif self._state == GameState.MUSIC_ROOM and self.music_room is not None:
            self.music_room.hide()
        elif self._state == GameState.CHARACTER_VIEWER and self.character_viewer is not None:
            self.character_viewer.hide()

        prev = self._prev_state if self._prev_state is not None else GameState.TITLE
        self.state = prev
        if self._state == GameState.TITLE:
            self.layers.clear_all()
            self._show_main_menu()

    def _hide_all_galleries(self) -> None:
        """隐藏所有鉴赏模式。"""
        if self.cg_gallery is not None:
            self.cg_gallery.hide()
        if self.music_room is not None:
            self.music_room.hide()
        if self.character_viewer is not None:
            self.character_viewer.hide()

    def _return_to_title(self) -> None:
        """返回标题画面。"""
        self._rewinds.clear()
        self._save_read()
        if self.script_executor is not None and self.script_executor.running:
            self.script_executor.running = False
        if self.audio is not None:
            self.audio.stop_voice()
            self.audio.stop_bgm(fade_out=1.0)
        self.fast_forward = False
        self.audio.stop_stage()
        self._resuming = False
        self.ui_manager.reset_story()
        self._poses.clear()
        if self.layers is not None:
            self.layers.clear_all()
        self._char_sprites.clear()
        if self.ui_manager is not None and self.ui_manager.dialog is not None:
            if self.ui_manager.dialog.visible:
                self.ui_manager.dialog.hide()
        self.state = GameState.TITLE
        self._show_main_menu()

    def _show_main_menu(self) -> None:
        """显示主菜单：加载标题背景 + 显示按钮。"""
        if self.main_menu is None or self.resource_manager is None or self.layers is None:
            return
        self.main_menu.show()
        logger.info("主菜单已显示")

    def _start_title_screen(self) -> None:
        """启动标题画面脚本。"""
        if self.script_executor is None:
            logger.error("标题画面启动失败: script_executor 未初始化")
            return
        script_path = "title.ws"
        try:
            self.script_executor.load(script_path)
            self.script_executor.start()
            logger.info("标题画面脚本已启动")
        except FileNotFoundError:
            logger.warning("标题画面脚本未找到: %s（引擎可正常运行）", script_path)
        except Exception:
            logger.error("标题画面启动失败", exc_info=True)

    def _unlock(self, flags: dict[str, bool]) -> None:
        fresh = {k: True for k, v in flags.items() if v and k not in self.flags
                 and k.endswith(("_seen", "_heard", "_clear"))}
        if fresh:
            self.flags.update(fresh)
            try:
                tmp = self._progress.with_suffix(".tmp")
                tmp.write_text(json.dumps(sorted(self.flags)), encoding="utf-8")
                tmp.replace(self._progress)
            except OSError:
                logger.warning("保存鉴赏记录失败", exc_info=True)

    def _show_load_menu(self) -> None:
        self.open_story_menu("load")

    def open_story_menu(self, mode: str) -> None:
        ui = self.ui_manager
        if self.story_menu.mode or ui.backlog.visible:
            return
        if ui.settings.visible and mode not in ("title", "quit", "reset"):
            return
        if self.state != GameState.NOVEL and not (
            self.state == GameState.TITLE and mode in ("load", "quick_load", "quit", "reset")
        ):
            return
        self.fast_forward = False
        if mode == "quick_load" and not self.quick_saves.revision(0):
            self.notify("暂无快速存档")
            return
        if mode not in ("save", "load") and not ui.settings.preferences.confirm[mode]:
            self._story_action(mode, 0)
        else:
            self.story_menu.show(mode)

    def _rewind_data(self, row: int) -> SaveData | None:
        point = self._rewinds.get(row)
        history = self.ui_manager.dialog.history_with_current()
        if point is None or row >= len(history) or history[row].get("kind") != "choice":
            return None
        return replace(point, dialogue_history=history[:row])

    def _preview_rewind(self, row: int) -> None:
        if self.story_menu.mode or not self.ui_manager.backlog.visible:
            return
        data = self._rewind_data(row)
        if data is not None:
            self.story_menu.preview_rewind(row, data)

    def _story_action(self, mode: str, slot: int) -> None:
        menu = self.story_menu
        if mode == "rewind":
            data = self._rewind_data(slot)
            if data is None or not self._apply_save_data(data, rewind=True):
                menu.show("rewind_error", message="无法恢复此选择，原进度已保留。")
                return
            for index in list(self._rewinds):
                if index >= slot:
                    del self._rewinds[index]
            menu.close()
            return
        if mode == "reset":
            menu.close()
            self.ui_manager.settings.reset_defaults()
            return
        if mode == "quick_load":
            menu.close()
            data = self.quick_saves.load(0)
            if data and self._apply_save_data(data):
                if data.version >= 3:
                    self.notify("已读取快速存档")
            else:
                self.notify("快速存档不可用或剧本不兼容")
            return
        if mode == "quit":
            menu.close()
            if self._window is not None:
                self._window.on_close()
            else:
                pyglet.app.exit()
            return
        if mode == "title":
            menu.close()
            if self.ui_manager.settings.visible:
                self.ui_manager.settings.hide()
            self._return_to_title()
            return
        if mode in ("save", "quick_save"):
            quick = mode == "quick_save"
            if quick:
                menu.close()
            exe = self.script_executor
            if exe.checkpoint is None:
                if quick:
                    self.notify("请在对白或选项处保存")
                else:
                    menu.show(mode, menu.page, "请在对白或选项处保存")
                return
            try:
                identity = exe.identity(exe.checkpoint)
            except ValueError as exc:
                if quick:
                    self.notify(str(exc))
                else:
                    menu.show(mode, menu.page, str(exc))
                return
            preview = getattr(exe.current_command, "text", "分支选择")
            history = self.ui_manager.dialog.get_history()
            if exe.waiting_choice:
                history = self.ui_manager.dialog.history_with_current()
            data = SaveData(script_file=exe.filepath, line_index=exe.checkpoint,
                            flags=exe.flags.copy(), background_id=self._scene_id,
                            characters_on_screen=self._line_stage if self._line_stage is not None and not exe.waiting_choice
                            else self._stage_entries(), bgm_file=self._track,
                            dialogue_history=history,
                            vars={k: v for k, v in self.variable_bank.items() if isinstance(v, int)},
                            extra_data={"preview": preview, "checkpoint": True, "identity": identity,
                                        "fired": self.ui_manager.dialog.fired if self._line_stage is not None and not exe.waiting_choice else 0})
            if quick:
                self.notify("已快速保存" if self.quick_saves.save(0, data) else "快速保存失败")
                return
            ok = self.save_system.save(slot, data)
            menu.show(mode, menu.page, f"已保存至 {slot or 100:02d} 号位置" if ok else "保存失败")
            return
        data = self.save_system.load(slot)
        if data is None or not self._apply_save_data(data):
            menu.show("load", menu.page, "存档与当前剧本不匹配")
            return
        menu.close()

    def _apply_save_data(self, data: SaveData, *, rewind: bool = False) -> bool:
        from script.executor import ScriptExecutor
        from script.commands import ChoiceCommand
        music = None
        candidate = ScriptExecutor(self, resources=self.resource_manager)
        try:
            candidate.load(data.script_file)
            if data.version > 3:
                return False
            if data.version == 3:
                index = candidate.resolve_checkpoint(data.line_index, data.extra_data.get("identity"))
                candidate.resume_at(index, data.flags)
                if rewind:
                    if not isinstance(candidate.current_command, ChoiceCommand):
                        return False
                    scene = data.background_id
                    if scene and not any(self.resource_manager.get_image(path) is not None
                                         for path in (f"images/{scene}.png", f"images/bg/{scene}.png")):
                        return False
                    for portrait in data.characters_on_screen:
                        path = self._portrait_files.get((portrait.char_id, portrait.pose),
                                                        f"images/{portrait.char_id}-{portrait.pose}.png")
                        if self.resource_manager.get_image(path) is None:
                            return False
                    if data.bgm_file and data.bgm_file != "静默":
                        music = self._open_bgm(data.bgm_file)
                        if music is None or not self.audio.play_bgm(music, volume=.7):
                            return False
            elif data.extra_data.get("checkpoint"):
                candidate.resume_at(data.line_index, data.flags)
                text = getattr(candidate.current_command, "text", "分支选择")
                if text != data.extra_data.get("preview"):
                    return False
            else:
                candidate.flags.update(data.flags)
                candidate.start()
                if data.label_name:
                    candidate.jump(data.label_name)
                if not candidate.running:
                    return False
        except (OSError, ValueError, SyntaxError):
            return False
        if not rewind:
            self._rewinds.clear()
        self.fast_forward = self.skip_held = False
        if data.version < 3:
            self.notify("旧存档无法完整核对剧情位置")
        self.events.off(Event.DIALOGUE_NEXT, self.script_executor.on_dialogue_next)
        self.audio.stop_stage()
        self._moves.clear()
        self._line_stage = None
        fired = data.extra_data.get("fired", 0)
        self._muted_until = fired if isinstance(fired, int) else 0
        self._resuming = (data.version == 3 or bool(data.extra_data.get("checkpoint"))) and not isinstance(
            candidate.current_command, ChoiceCommand)
        self.script_executor = candidate
        self.events.on(Event.DIALOGUE_NEXT, candidate.on_dialogue_next)
        self.main_menu.hide()
        self.ui_manager.reset_story(data.dialogue_history)
        self.audio.stop_voice()
        if music is None:
            self.audio.stop_bgm()
        self.layers.clear_all()
        self._char_sprites.clear()
        self._poses.clear()
        self._track = self._scene_id = ""
        self.variable_bank.clear()
        variables = data.extra_data.get("variables") if rewind else None
        self.variable_bank.update(deepcopy(variables) if isinstance(variables, dict) else data.vars)
        self._unlock(data.flags)
        self.state = GameState.NOVEL
        if data.background_id:
            self._on_scene_start(scene_id=data.background_id)
        self._fade_remaining = 0.
        self._scene_fade.opacity = 0
        for entry in data.characters_on_screen:
            self._on_show(char=entry.char_id, pose=entry.pose, position=entry.position)
            actor = self._char_sprites.get(entry.char_id)
            if actor is not None:
                actor.set_opacity(entry.opacity)
                actor.restore(entry.transform)
        if data.bgm_file:
            if music is not None:
                self._track = data.bgm_file
            else:
                self._on_bgm(track=data.bgm_file)
            position = data.extra_data.get("bgm_position")
            if rewind and isinstance(position, (float, int)):
                self.audio.restore_bgm_position(position)
        if (isinstance(candidate.current_command, ChoiceCommand) and data.dialogue_history
                and data.dialogue_history[-1].get("kind") != "choice"):
            last = data.dialogue_history[-1]
            self.ui_manager.dialog.reset(data.dialogue_history[:-1])
            self.ui_manager.dialog.show_text(last["speaker"], last["text"])
            self.ui_manager.dialog.finish(last_page=True)
        return True

    # ── 子系统注册 ──────────────────────────────────────────

    def register(self, name: str, subsystem: Any) -> None:
        """按属性名注册子系统。

        Args:
            name: 子系统属性名（如 ``"audio"``）。
            subsystem: 子系统实例。

        Raises:
            AttributeError: 若 name 不是预设的子系统槽位。
        """
        if not hasattr(self, name):
            raise AttributeError(f"未知的子系统槽位: {name}")
        setattr(self, name, subsystem)
        logger.debug("子系统 '%s' 已注册", name)

    # ── 清理 ────────────────────────────────────────────────

    def shutdown(self) -> None:
        """释放所有子系统资源。"""
        logger.info("引擎关闭中...")
        self._save_read()
        self.main_menu.hide()
        self.cg_gallery.hide()
        self.character_viewer.hide()
        self.music_room.hide(resume=False)
        if self.audio is not None:
            self.audio.shutdown()
        if self.ui_manager.settings.visible:
            self.ui_manager.settings.dispose()
        self.ui_manager.reset_story()
        self.story_menu.close()
        if self.resource_manager is not None:
            self.resource_manager.shutdown()
        self._notice.delete()
        self._notice_bg.delete()
        self.back_button.delete()
        self.events.clear()
        logger.info("引擎已关闭")
