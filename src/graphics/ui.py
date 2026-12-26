"""
UI Module — 对话框 / 选项菜单 / 对话回看 / 设置面板
====================================================
剧情与设置通过 UIRuntime 组织组件，回看仍使用 pyglet 控件，
通过依赖注入获取 Batch、Group、EventBus 等资源。

百分比定位 + 状态机驱动，交互逻辑与绘制分离，便于测试。

用法::

    from graphics.ui import UIManager

    ui = UIManager(
        batch=layers.batch,
        ui_group=layers.get_group(Layer.UI),
        width=config.width,
        height=config.height,
        event_bus=game.events,
        audio_manager=game.audio,
        window=window,
    )
    game.register("ui_manager", ui)
"""

from __future__ import annotations

import logging
from .dialogue import ChoiceMenu as ChoiceMenu, DialogBox as DialogBox
from .typography import label as make_label
from .spring import INK, SEA, PINK, PAPER, WHITE
from abc import ABC, abstractmethod
from typing import Any

import pyglet.graphics
import pyglet.shapes
import pyglet.text
import pyglet.window
from pyglet.graphics import Batch, Group

from core.events import Event, EventBus
from .settings import SettingsPanel as SettingsPanel

logger = logging.getLogger(__name__)


# ── 百分比定位 ────────────────────────────────────────────────


def pct_x(percent: float, width: int) -> int:
    """将百分比宽度转换为像素 X 坐标。"""
    return int(width * percent / 100.0)


def pct_y(percent: float, height: int) -> int:
    """将百分比高度转换为像素 Y 坐标。"""
    return int(height * percent / 100.0)


class BackButton:
    """所有二级页面共用的返回入口，最后绘制以覆盖全屏 CG。"""

    def __init__(self, width: int, height: int) -> None:
        self._rect = pyglet.shapes.RoundedRectangle(
            x=width - 162, y=height - 62, width=134, height=42, radius=21, color=SEA)
        self._label = make_label(
            "返回   Esc", font_name="Microsoft YaHei", font_size=13, weight="bold",
            x=width - 95, y=height - 41, anchor_x="center", anchor_y="center",
            color=(*WHITE, 255))
        self._pointer = (-1, -1)

    def contains(self, x: int, y: int) -> bool:
        r = self._rect
        return r.x <= x <= r.x + r.width and r.y <= y <= r.y + r.height

    def motion(self, x: int, y: int) -> None:
        self._pointer = (x, y)

    def draw(self, caption: str) -> None:
        if caption != self._label.text:
            self._label.text = caption
        self._rect.color = PINK if self.contains(*self._pointer) else SEA
        self._rect.draw()
        self._label.draw()

    def delete(self) -> None:
        self._rect.delete()
        self._label.delete()


# ── UIElement ABC ─────────────────────────────────────────────


class UIElement(ABC):
    """UI 元素抽象基类。

    所有 UI 组件遵循 show/hide/update/draw 生命周期。
    Batch 中的对象由 pyglet 自动绘制，draw() 通常为空。
    """

    def __init__(self) -> None:
        self._visible = False

    @property
    def visible(self) -> bool:
        return self._visible

    @abstractmethod
    def show(self) -> None: ...

    @abstractmethod
    def hide(self) -> None: ...

    @abstractmethod
    def update(self, dt: float) -> None: ...

    @abstractmethod
    def draw(self) -> None: ...


# ── BacklogViewer ─────────────────────────────────────────────


class BacklogViewer(UIElement):
    """对话回看 — 全屏半透明遮罩 + 滚动历史记录。

    - 鼠标滚轮上下滚动
    - 点击遮罩空白区域关闭
    - 点击内容区域不关闭（防止误触）
    """

    def __init__(
        self,
        batch: Batch,
        ui_group: Group,
        width: int,
        height: int,
        font_name: str | None = None,
        font_size: int = 18,
    ) -> None:
        super().__init__()
        self._batch = batch
        self._group = ui_group
        self._width = width
        self._height = height
        self._font_name = font_name
        self._font_size = font_size

        self._overlay: pyglet.shapes.Rectangle | None = None
        self._header: pyglet.text.Label | None = None
        self._entry_labels: list[pyglet.text.Label] = []
        self._entries: list[dict[str, str]] = []
        self._scroll_offset: float = 0.0
        self._max_scroll: float = 0.0

        # 内容区域（用于判断点击是否在内容区）
        self._content_left = pct_x(10, width)
        self._content_right = pct_x(90, width)
        self._content_top = pct_y(90, height)
        self._content_bottom = pct_y(10, height)

    # ── 公开方法 ──────────────────────────────────────────

    def show(self, history: list[dict[str, str]] | None = None) -> None:
        """显示回看界面。

        Args:
            history: 对话历史列表。若为 None 则使用上次的。
        """
        if history is not None:
            self._entries = history
        self._scroll_offset = 0.0
        self._visible = True
        self._ensure_overlay()
        self._rebuild_labels()

    def hide(self) -> None:
        """关闭回看。"""
        self._visible = False
        self._delete_overlay()
        self._delete_labels()

    def update(self, dt: float) -> None:
        """更新标签位置（滚动时）。"""
        if not self._visible:
            return
        self._apply_scroll()

    def page(self, direction: int) -> None:
        if direction < 0 and self._scroll_offset == 0:
            self.hide()
            return
        self.handle_scroll(direction * (self._content_top - self._content_bottom - 76) / 40)

    def handle_scroll(self, dy: float) -> None:
        """鼠标滚轮滚动。

        Args:
            dy: 滚动方向（正=向上，负=向下）。
        """
        self._scroll_offset = max(
            0.0, min(self._max_scroll, self._scroll_offset + dy * 40)
        )

    def handle_click(self, x: float, y: float) -> bool:
        """点击处理。

        Returns:
            True: 点击在内容区外，已关闭回看。
            False: 点击在内容区内，不关闭。
        """
        if (
            self._content_left <= x <= self._content_right
            and self._content_bottom <= y <= self._content_top
        ):
            return False
        self.hide()
        return True

    def draw(self) -> None:
        """背景与文字由 Batch 分层绘制。"""

    def _ensure_overlay(self) -> None:
        if self._overlay is not None:
            return
        self._overlay = pyglet.shapes.Rectangle(
            0, 0, self._width, self._height, color=PAPER, batch=self._batch,
            group=Group(order=-1, parent=self._group))
        self._overlay.opacity = 245
        self._header = make_label(
            "对话回看   /   HISTORY" if self._entries else "对话回看   /   暂无历史记录",
            x=self._content_left, y=self._height - 54, font_name=self._font_name,
            font_size=19, weight="bold", color=(*PINK, 255), batch=self._batch, group=self._group)

    def _delete_overlay(self) -> None:
        if self._overlay is not None:
            self._overlay.delete()
            self._overlay = None
        if self._header:
            self._header.delete()
            self._header = None

    def _rebuild_labels(self) -> None:
        self._delete_labels()

        line_h = 76
        # 内容区域从 content_top 向下排列
        y = self._content_top - line_h

        # 复用一屏的文本对象，长篇读档后也不必创建几百个隐藏标签。
        self._first_row = -1
        visible_height = self._content_top - self._content_bottom
        capacity = visible_height // line_h + 1
        for entry in reversed(self._entries[-capacity:]):
            speaker = entry.get("speaker", "") or "旁白"
            text = entry.get("text", "")

            # 说话人标签
            name_label = make_label(
                speaker, font_name=self._font_name, font_size=15, anchor_y="top",
                x=self._content_left, y=y,
                color=(*SEA, 255),
                batch=self._batch, group=self._group,
            )
            self._entry_labels.append(name_label)

            # 对话文本标签
            text_x = self._content_left + pct_x(15, self._width)
            text_label = make_label(
                text, font_name=self._font_name, font_size=15, anchor_y="top",
                x=text_x, y=y,
                color=(*INK, 255), multiline=True,
                width=self._content_right - text_x,
                batch=self._batch, group=self._group,
            )
            self._entry_labels.append(text_label)

            y -= line_h

        # 计算可滚动范围
        total_lines = len(self._entries)
        total_height = max(0, total_lines * line_h)
        visible_height = self._content_top - self._content_bottom
        self._max_scroll = max(0.0, total_height - visible_height + line_h)
        self._apply_scroll()

    def _apply_scroll(self) -> None:
        """将滚动偏移应用到所有标签。"""
        line_h = 76
        first = int(self._scroll_offset // line_h)
        y_base = self._content_top - line_h + self._scroll_offset % line_h
        for i, label in enumerate(self._entry_labels):
            row = i // 2
            index = len(self._entries) - 1 - first - row
            y = y_base - row * line_h
            if first != self._first_row and index >= 0:
                item = self._entries[index]
                label.text = (item.get("speaker") or "旁白") if i % 2 == 0 else item.get("text", "")
            label.y = y
            label.visible = index >= 0 and self._content_bottom <= y <= self._content_top
        self._first_row = first

    def _delete_labels(self) -> None:
        for label in self._entry_labels:
            label.delete()
        self._entry_labels.clear()


# ── UIManager ─────────────────────────────────────────────────


class UIManager:
    """UI 管理器 — 组装 4 个组件，管理生命周期，路由输入事件。

    事件路由优先级（从高到低）：
    1. Settings 可见 → 只路由到 settings
    2. Backlog 可见 → backlog（点击 / 滚轮），停止传播
    3. Choice 可见 → choice（点击 / 键盘），阻塞 dialog
    4. Dialog 可见 → dialog（点击）
    """

    def __init__(
        self,
        batch: Batch,
        ui_group: Group,
        width: int,
        height: int,
        event_bus: EventBus,
        audio_manager: Any = None,
        window: Any = None,
        font_name: str = "Microsoft YaHei",
    ) -> None:
        self._width = width
        self._height = height
        self._event_bus = event_bus

        # 创建 4 个 UI 组件（显式传入 font_name 以避免 DirectWrite bug）
        self._concealed = False
        self.dialog = DialogBox(
            batch, Group(order=1, parent=ui_group), width, height, font_name=font_name, event_bus=event_bus,
        )
        self.choice = ChoiceMenu(
            batch, Group(order=2, parent=ui_group), width, height, font_name=font_name, event_bus=event_bus,
        )
        self.backlog = BacklogViewer(
            batch, Group(order=3, parent=ui_group), width, height, font_name=font_name,
        )
        self.settings = SettingsPanel(
            batch, Group(order=4, parent=ui_group), width, height,
            audio_manager=audio_manager, window=window,
        )

        self.dialog.on_action = self._dialog_action

        # 文本速度回调：设置面板 → 对话框
        self.settings.set_text_speed_callback(self.dialog.set_speed)
        self.settings.on_option = self._apply_option
        self.settings.on_action = lambda mode: event_bus.emit("story_menu", mode=mode)

        # 订阅事件总线
        event_bus.on(Event.CLICK, self._on_click)
        event_bus.on(Event.KEY_PRESS, self._on_key)
        event_bus.on("scroll", self._on_scroll)

        logger.info("UIManager 已初始化: %dx%d", width, height)

    # ── 公开方法 ──────────────────────────────────────────

    def update(self, dt: float) -> None:
        """每帧更新所有可见组件。"""
        if self.settings.visible:
            self.settings.update(dt)
        elif self.backlog.visible:
            self.backlog.update(dt)
        elif self.choice.visible:
            self.choice.update(dt)
            if self.dialog.visible:
                self.dialog.update_visuals(dt)
        elif self.dialog.visible:
            self.dialog.update(dt)

    def _apply_option(self, key: str, value: float) -> None:
        if key == "opacity":
            self.dialog.set_opacity(value)
        elif key == "delay":
            self.dialog.auto_delay = value

    def reset_story(self, history: list[dict[str, str]] | None = None) -> None:
        self._concealed = False
        self.choice.hide()
        self.backlog.hide()
        self.dialog.reset(history)

    def show_story_settings(self) -> None:
        self.settings.show(on_title=lambda: self._event_bus.emit("story_menu", mode="title"))

    def _dialog_action(self, name: str) -> None:
        if name == "hide":
            self._concealed = True
            self.dialog.conceal()
        elif name == "settings":
            self.show_story_settings()
        elif name == "history":
            self.backlog.show(self.dialog.history_with_current())
        elif name in ("save", "load"):
            self._event_bus.emit("story_menu", mode=name)

    def restore_dialog(self) -> bool:
        if not self._concealed:
            return False
        self._concealed = False
        self.dialog.show()
        return True

    def handle_mouse_motion(self, x: float, y: float) -> None:
        """鼠标移动（由 GameWindow.on_mouse_motion 直接调用）。"""
        if self.settings.visible or self.backlog.visible:
            return
        if self.choice.visible:
            self.choice.handle_mouse_motion(x, y)
        if self.dialog.visible:
            self.dialog.handle_mouse_motion(x, y)

    def handle_mouse_drag(self, x: float, y: float) -> None:
        """鼠标拖动（由 GameWindow.on_mouse_drag 直接调用）。"""
        if self.settings.visible:
            self.settings.handle_mouse_drag(x, y)

    def handle_mouse_release(self, x: float, y: float) -> None:
        """鼠标释放（由 GameWindow.on_mouse_release 直接调用）。"""
        if self.settings.visible:
            self.settings.handle_mouse_release(x, y)

    # ── 事件回调 ──────────────────────────────────────────

    def _on_click(self, **kwargs: Any) -> None:
        x = float(kwargs["x"])
        y = float(kwargs["y"])

        # 1. Settings 优先
        if self.settings.visible:
            self.settings.handle_click(x, y)
            return

        # 2. Backlog 可见时只路由给它，停止传播
        if self.backlog.visible:
            self.backlog.handle_click(x, y)
            return

        # 3. 分支暂停正文，仍允许工具栏操作
        if self.restore_dialog():
            return
        if self.choice.visible and self.choice.handle_click(x, y):
            return
        if self.dialog.visible and self.dialog.activate_tool(x, y):
            return
        if self.dialog.visible and not self.choice.visible:
            self.dialog.set_auto(False)
            self.dialog.handle_click(x, y)

    def _on_key(self, **kwargs: Any) -> None:
        symbol = int(kwargs["symbol"])

        _key = pyglet.window.key

        # ESC 优先 —— 关闭 backlog 或 settings
        if symbol == _key.ESCAPE:
            if self.backlog.visible:
                self.backlog.hide()
                return
            if self.settings.visible:
                self.settings.hide()
                return
            return

        if self.settings.visible:
            return

        if self.backlog.visible:
            if symbol in (_key.UP, _key.DOWN):
                self.backlog.handle_scroll(2 if symbol == _key.UP else -2)
            return
        if symbol in (_key.SPACE, _key.ENTER) and self.restore_dialog():
            return
        if not self.choice.visible and symbol in (_key.SPACE, _key.ENTER):
            if self.dialog.visible:
                self.dialog.handle_click(0, 0)
            return
        # Backlog: 对话可见时 ↑ 打开回看
        if symbol == _key.UP and self.dialog.visible and not self.choice.visible:
            self.backlog.show(self.dialog.history_with_current())
            return

        # ChoiceMenu 键盘导航
        if self.choice.visible:
            if symbol == _key.UP:
                self.choice.handle_key(-1)
            elif symbol == _key.DOWN:
                self.choice.handle_key(1)
            elif symbol in (_key.ENTER, _key.SPACE):
                self.choice.handle_key(0)

    def _on_scroll(self, **kwargs: Any) -> None:
        dy = float(kwargs.get("scroll_y", 0))
        if self.settings.visible:
            return
        if self.backlog.visible:
            self.backlog.handle_scroll(dy)
        elif self.dialog.visible and not self.choice.visible and dy > 0:
            self.backlog.show(self.dialog.history_with_current())
