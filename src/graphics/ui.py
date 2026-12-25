"""
UI Module — 对话框 / 选项菜单 / 对话回看 / 设置面板
====================================================
所有 UI 元素使用 pyglet 基础图形（Rectangle + Label），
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
from functools import partial
from math import sin
from .typography import label as make_label
from .spring import INK, MUTED, SEA, PINK, PAPER, WHITE, enter, approach, tint
from abc import ABC, abstractmethod
from typing import Any, Callable

import pyglet.graphics
import pyglet.shapes
import pyglet.text
import pyglet.window
from pyglet.graphics import Batch, Group

from core.events import Event, EventBus
from systems.preferences import Preferences, RANGES, DEFAULTS, CONFIRMATIONS
from .keyboard import KeyboardDiagram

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


# ── DialogBox ─────────────────────────────────────────────────


class DialogBox(UIElement):
    """底部对话框 — 打字机效果 + 点击继续。

    职责：
    - 显示说话人姓名和逐字符出现的文本
    - 打字完成时闪烁点击指示器
    - 点击：未完成→立即完成，已完成→emit DIALOGUE_NEXT
    - 自动保存对话历史（供 BacklogViewer 回看）
    """

    def __init__(
        self,
        batch: Batch,
        ui_group: Group,
        width: int,
        height: int,
        font_name: str | None = None,
        font_size: int = 22,
        chars_per_second: float = 60.0,
        event_bus: EventBus | None = None,
    ) -> None:
        super().__init__()
        self._batch = batch
        self._group = ui_group
        self._width = width
        self._height = height
        self._font_name = font_name
        self._font_size = font_size
        self._chars_per_second = chars_per_second
        self._event_bus = event_bus

        # pyglet 对象（hide 时 delete，show_text 时重建）
        self._box: pyglet.shapes.RoundedRectangle | None = None
        self._badge: pyglet.shapes.RoundedRectangle | None = None
        self._tools: list[pyglet.text.Label] = []
        self._shortcuts: list[pyglet.text.Label] = []
        self._age = self._fraction = 0.0
        self.auto_delay = 1.4
        self.box_alpha = 236
        self.auto = False
        self._auto_time = 0.0
        self.voice: str | None = None
        self._tool_hover = -1
        self._name_label: pyglet.text.Label | None = None
        self._text_label: pyglet.text.Label | None = None
        self._indicator: pyglet.text.Label | None = None

        # 打字机状态
        self._current_speaker: str = ""
        self._full_text: str = ""
        self._visible_chars: int = 0
        self._finished: bool = False
        self._indicator_visible: bool = False
        self._indicator_timer: float = 0.0

        # 对话历史
        self._history: list[dict[str, str]] = []

    # ── 公开方法 ──────────────────────────────────────────

    def show_text(self, name: str, text: str, voice: str | None = None) -> None:
        """显示新对话。若已有未保存文本，先保存到历史。

        Args:
            name: 说话人姓名（空字符串表示旁白）。
            text: 对话文本。
            voice: 语音文件名（由 Game 调度播放）。
        """
        # 保存上一条到历史
        if self._full_text:
            self._history.append({
                "speaker": self._current_speaker,
                "text": self._full_text,
            })

        self.voice = voice
        self._fraction = self._auto_time = 0.0
        self._current_speaker = name
        self._full_text = text
        self._visible_chars = 0
        self._finished = False
        self._indicator_timer = 0.0
        self._indicator_visible = False

        self._visible = True
        self._ensure_objects()
        if self._name_label:
            self._name_label.text = name or "旁 白"
        if self._text_label:
            self._text_label.text = ""
        if self._indicator:
            self._indicator.text = ""

    def update(self, dt: float) -> None:
        """每帧推进打字机或闪烁指示器。"""
        if not self._visible:
            return

        self._age += dt
        if self._box and self._age - dt < .32:
            self._box.opacity = round(self.box_alpha * (.72 + .28 * enter(self._age / .32)))
        if self._indicator:
            self._indicator.y = 53 + 3 * sin(self._age * 5)
        if self._finished:
            self._auto_time += dt
            if self.auto and self._auto_time >= self.auto_delay + len(self._full_text) * .045:
                self._auto_time = 0
                self.handle_click(0, 0)
            self._indicator_timer += dt
            if self._indicator_timer >= 0.5:
                self._indicator_timer -= 0.5
                self._indicator_visible = not self._indicator_visible
                if self._indicator:
                    self._indicator.text = "▼"
                    self._indicator.opacity = 255 if self._indicator_visible else 155
        else:
            self._fraction += dt * self._chars_per_second
            count = int(self._fraction + 1e-9)
            self._fraction -= count
            self._visible_chars += count
            if self._visible_chars >= len(self._full_text):
                self._visible_chars = len(self._full_text)
                self._finished = True
                if self._indicator:
                    self._indicator_visible = True
                    self._indicator.text = "▼"
                if self._event_bus:
                    self._event_bus.emit(Event.DIALOGUE_COMPLETE)
            if self._text_label:
                self._text_label.text = self._full_text[:self._visible_chars]

    def is_finished(self) -> bool:
        """打字机是否已完成全部文本显示。"""
        return self._finished

    def finish(self) -> None:
        """立即显示完整文本，跳过打字机动画。"""
        self._visible_chars = len(self._full_text)
        self._finished = True
        if self._text_label:
            self._text_label.text = self._full_text
        if self._indicator:
            self._indicator_visible = True
            self._indicator.text = "▼"

    def handle_click(self, x: float, y: float) -> None:
        """处理点击事件。

        - 打字未完成 → 立即完成
        - 已完成 → emit DIALOGUE_NEXT，脚本系统继续
        """
        if not self._finished:
            self.finish()
        elif self._event_bus:
            self._event_bus.emit(Event.DIALOGUE_NEXT)

    def get_history(self) -> list[dict[str, str]]:
        """返回对话历史副本（供 BacklogViewer 使用）。"""
        return list(self._history)

    def history_with_current(self) -> list[dict[str, str]]:
        entries = self.get_history()
        if self._full_text:
            entries.append({"speaker": self._current_speaker, "text": self._full_text})
        return entries

    def toggle_auto(self) -> None:
        self.auto = not self.auto
        self._auto_time = 0
        self.hover_tool(self._tool_hover)

    def set_opacity(self, value: float) -> None:
        self.box_alpha = round(255 * value)
        if self._box:
            self._box.opacity = self.box_alpha

    def set_speed(self, chars_per_second: float) -> None:
        """动态调整打字速度。"""
        self._chars_per_second = chars_per_second

    def show(self) -> None:
        """显示对话框（无操作 —— 由 show_text 控制可见性）。"""
        self._visible = True
        self._ensure_objects()
        if self._finished:
            self.finish()

    def hide(self) -> None:
        """隐藏对话框并清理 pyglet 对象。"""
        # 保存当前文本到历史（防止切换场景时丢失）
        if self._full_text and not self._finished:
            self._history.append({
                "speaker": self._current_speaker,
                "text": self._full_text,
            })
        self.auto = False
        self._visible = False
        self._delete_objects()

    def draw(self) -> None:
        """空 —— Batch 自动绘制。"""

    # ── 内部 ──────────────────────────────────────────────

    def _ensure_objects(self) -> None:
        """确保 pyglet 对象存在（幂等）。"""
        if self._box is not None:
            return
        self._age = 0
        w = self._width
        x, y = round(.055 * w), 29
        back = Group(order=0, parent=self._group)
        front = Group(order=1, parent=self._group)
        text = Group(order=2, parent=self._group)
        self._box = pyglet.shapes.RoundedRectangle(
            x=x, y=y, width=w - 2 * x, height=158, radius=22,
            color=PAPER, batch=self._batch, group=back)
        self._box.opacity = round(self.box_alpha * .72)
        self._badge = pyglet.shapes.RoundedRectangle(
            x=x + 30, y=166, width=184, height=43, radius=21,
            color=PINK, batch=self._batch, group=front)
        self._name_label = make_label(
            self._current_speaker or "旁 白", font_name=self._font_name, font_size=16,
            weight="bold", x=x + 122, y=188, anchor_x="center", anchor_y="center",
            color=(*WHITE, 255), batch=self._batch, group=text)
        self._text_label = make_label(
            self._full_text[:self._visible_chars], font_name=self._font_name, font_size=18,
            x=x + 48, y=149, anchor_y="top", color=(*INK, 255),
            width=w - 2 * x - 96, multiline=True, batch=self._batch, group=text)
        self._indicator = make_label(
            "", font_name=self._font_name, font_size=14, x=w-x-42, y=53,
            color=(*PINK, 255), anchor_x="center", batch=self._batch, group=text)
        for index, title in enumerate(("自动", "回看", "设置", "隐藏")):
            self._tools.append(make_label(
                title, font_name=self._font_name, font_size=12, weight="bold",
                x=w-x-343+index*76, y=55, anchor_x="center", anchor_y="center",
                color=(*MUTED, 255), batch=self._batch, group=text))
        for i, name in enumerate(("存档", "读档")):
            self._shortcuts.append(make_label(
                name, font_name=self._font_name, font_size=12, weight="bold",
                x=x+66+i*76, y=55, anchor_x="center", anchor_y="center",
                color=(*SEA, 255), batch=self._batch, group=text))
        self.hover_tool(-1)

    def reset(self, history: list[dict[str, str]] | None = None) -> None:
        self.conceal()
        self.auto = False
        self._full_text = ""
        self._history = list(history or [])

    def tool_at(self, x: float, y: float) -> int:
        delta = x - round(.055 * self._width) - 66
        shortcut = round(delta / 76)
        if 0 <= shortcut < len(self._shortcuts) and abs(delta - shortcut*76) < 33 and 37 <= y <= 73:
            return 4 + shortcut
        start = self._width - round(.055 * self._width) - 343
        i = round((x - start) / 76)
        if 0 <= i < len(self._tools) and abs(x-start-i*76) < 33 and 37 <= y <= 73:
            return i
        return -1

    def hover_tool(self, index: int) -> None:
        for i, item in enumerate(self._shortcuts):
            item.color = (*(PINK if index == i+4 else SEA), 255)
            item.y = 58 if index == i+4 else 55
        self._tool_hover = index
        for i, label in enumerate(self._tools):
            label.color = (*(PINK if index == i or (i == 0 and self.auto) else MUTED), 255)
            label.y = 58 if index == i else 55

    def conceal(self) -> None:
        """临时隐藏文字，不推进剧情或向历史重复写入。"""
        self._visible = False
        self._delete_objects()

    def _delete_objects(self) -> None:
        for obj in (self._box, self._badge, self._name_label, self._text_label,
                    self._indicator, *self._tools, *self._shortcuts):
            if obj is not None:
                obj.delete()
        self._badge = None
        self._tools.clear()
        self._shortcuts.clear()
        self._box = None
        self._name_label = None
        self._text_label = None
        self._indicator = None


# ── ChoiceMenu ────────────────────────────────────────────────


class ChoiceMenu(UIElement):
    """选项菜单 — 垂直按钮列表，键盘 + 鼠标交互。

    选中某一项时通过 event_bus 发出 ``"choice_selected"`` 事件，
    携带 ``index`` 参数，脚本系统监听此事件跳转到对应分支。
    """

    # 颜色常量
    _COLOR_NORMAL = PAPER

    def __init__(
        self,
        batch: Batch,
        ui_group: Group,
        width: int,
        height: int,
        font_name: str | None = None,
        font_size: int = 22,
        event_bus: EventBus | None = None,
    ) -> None:
        super().__init__()
        self._batch = batch
        self._group = ui_group
        self._width = width
        self._height = height
        self._font_name = font_name
        self._font_size = font_size
        self._event_bus = event_bus

        self._choices: list[tuple[str, Any]] = []
        self._selected_index: int = 0
        self._hover_index: int = -1
        self._buttons: list[tuple[pyglet.shapes.RoundedRectangle, pyglet.text.Label]] = []

    # ── 公开方法 ──────────────────────────────────────────

    def show(self, choices: list[tuple[str, Any]] | None = None) -> None:
        """显示选项菜单。

        Args:
            choices: 选项列表 [(显示文本, tag), ...]。若为 None 则使用上次的。
        """
        if choices is not None:
            self._choices = choices
        self._selected_index = -1
        self._hover_index = -1
        self._age = 0.0
        self._focus = [0.0] * len(self._choices)
        self._visible = True
        self._build_buttons()
        self.update(0.0)

    def hide(self) -> None:
        """隐藏并清理按钮。"""
        self._visible = False
        self._delete_buttons()

    def update(self, dt: float) -> None:
        """更新按钮高亮状态。"""
        if not self._visible:
            return
        self._age += dt
        for i, (rect, label) in enumerate(self._buttons):
            active = i in (self._selected_index, self._hover_index)
            level = self._focus[i] = approach(self._focus[i], active, dt)
            alpha = enter((self._age - i * .055) / .28)
            rect.x = int((self._width - rect.width) / 2 - 35 * (1 - alpha) + 10 * level)
            label.x = rect.x + rect.width // 2
            rect.color = tint(PAPER, PINK, level)
            rect.opacity = round(242 * alpha)
            label.color = (*tint(INK, WHITE, level), round(255 * alpha))

    def handle_key(self, direction: int) -> None:
        """键盘上下选择。

        Args:
            direction: -1 为上，1 为下。
        """
        if not self._choices:
            return
        self._hover_index = -1
        self._selected_index = max(
            0, min(len(self._choices) - 1, self._selected_index + direction)
        )

    def handle_click(self, x: float, y: float) -> None:
        """鼠标点击 —— 命中选项则选中并发出事件。"""
        for i, (rect, _label) in enumerate(self._buttons):
            if (
                rect.x <= x <= rect.x + rect.width
                and rect.y <= y <= rect.y + rect.height
            ):
                self._on_selected(i)
                return

    def handle_mouse_motion(self, x: float, y: float) -> None:
        """鼠标移动 —— 更新悬停索引。"""
        self._hover_index = -1
        self._selected_index = -1
        for i, (rect, _label) in enumerate(self._buttons):
            if (
                rect.x <= x <= rect.x + rect.width
                and rect.y <= y <= rect.y + rect.height
            ):
                self._hover_index = i
                return

    def draw(self) -> None:
        """空 —— Batch 自动绘制。"""

    # ── 内部 ──────────────────────────────────────────────

    def _on_selected(self, index: int) -> None:
        """选中某个选项：隐藏菜单，发出事件。"""
        tag = self._choices[index][1]
        self.hide()
        if self._event_bus:
            self._event_bus.emit("choice_selected", index=index, tag=tag)

    def _build_buttons(self) -> None:
        """根据 _choices 创建所有按钮矩形 + 标签。"""
        self._delete_buttons()

        n = len(self._choices)
        if n == 0:
            return

        btn_w = pct_x(50, self._width)
        btn_h = 52
        spacing = 13
        total_h = n * btn_h + (n - 1) * spacing
        start_y = (self._height // 2) + (total_h // 2) - btn_h
        start_x = (self._width - btn_w) // 2

        for i, (text, _tag) in enumerate(self._choices):
            by = start_y - i * (btn_h + spacing)
            rect = pyglet.shapes.RoundedRectangle(
                radius=26, x=start_x, y=by, width=btn_w, height=btn_h,
                color=self._COLOR_NORMAL,
                batch=self._batch, group=self._group,
            )
            rect.opacity = 0

            label = make_label(
                text, font_name=self._font_name, font_size=self._font_size,
                x=start_x + btn_w // 2, y=by + btn_h // 2,
                color=(255, 255, 255, 255),
                anchor_x="center", anchor_y="center",
                batch=self._batch, group=self._group,
            )
            self._buttons.append((rect, label))

    def _delete_buttons(self) -> None:
        """删除所有按钮对象。"""
        for rect, label in self._buttons:
            rect.delete()
            label.delete()
        self._buttons.clear()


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


# ── SettingsPanel ─────────────────────────────────────────────


class _Slider:
    """音量 / 速度滑块的内部状态 + pyglet 对象。"""

    __slots__ = (
        "name", "bar", "handle", "label", "value_label",
        "min_val", "max_val", "current", "on_change",
    )

    def __init__(
        self,
        name: str,
        bar: pyglet.shapes.Rectangle,
        handle: pyglet.shapes.RoundedRectangle,
        label: pyglet.text.Label,
        value_label: pyglet.text.Label,
        min_val: float,
        max_val: float,
        current: float,
        on_change: Callable[[float], None],
    ) -> None:
        self.name = name
        self.bar = bar
        self.handle = handle
        self.label = label
        self.value_label = value_label
        self.min_val = min_val
        self.max_val = max_val
        self.current = current
        self.on_change = on_change

    def set_value(self, value: float) -> None:
        self.current = max(self.min_val, min(self.max_val, value))
        self._update_handle()
        self._update_label()
        self.on_change(self.current)

    def set_value_from_x(self, x: float) -> None:
        """根据 x 坐标设置值（拖动时使用，不做范围判断）。"""
        if self.bar.width <= 0:
            return
        t = (x - self.bar.x) / self.bar.width
        self.current = self.min_val + t * (self.max_val - self.min_val)
        self.current = max(self.min_val, min(self.max_val, self.current))
        self._update_handle()
        self._update_label()
        self.on_change(self.current)

    def hit_handle(self, x: float, y: float) -> bool:
        return (
            self.handle.x <= x <= self.handle.x + self.handle.width
            and self.handle.y <= y <= self.handle.y + self.handle.height
        )

    def hit_bar(self, x: float, y: float) -> bool:
        return (
            self.bar.x <= x <= self.bar.x + self.bar.width
            and self.bar.y - 10 <= y <= self.bar.y + self.bar.height + 10
        )

    def delete(self) -> None:
        for obj in (self.bar, self.handle, self.label, self.value_label):
            obj.delete()

    def _update_handle(self) -> None:
        if self.max_val == self.min_val:
            return
        t = (self.current - self.min_val) / (self.max_val - self.min_val)
        self.handle.x = int(self.bar.x + t * self.bar.width - self.handle.width / 2)

    def _update_label(self) -> None:
        if self.name == "自动等待":
            self.value_label.text = f"{self.current:.1f} 秒"
        elif self.name == "快进速度":
            self.value_label.text = f"{self.current:.1f} 句/秒"
        elif self.max_val <= 1.0:
            self.value_label.text = f"{int(self.current * 100)}%"
        else:
            self.value_label.text = f"{int(self.current)}"


class SettingsPanel(UIElement):
    """系统设置，六个分页共享偏好与底栏。"""

    PAGES = (
        ("显示", "DISPLAY", "切换窗口与全屏，调整标题画面左侧的浅色遮罩。"),
        ("程序", "PROGRAM", "调整持续快进与按住 Ctrl 快进的速度。遇到选项自动停止。"),
        ("文本", "TEXT", "调整逐字显示速度，以及自动模式下的基础等待时间。"),
        ("声音", "SOUND", "分别调整各声道音量。主音量会影响所有声音。"),
        ("确认", "DIALOG", "开启后，执行对应操作前会询问。永久删除存档始终需要确认。"),
        ("快捷键", "SHORTCUT", "将鼠标移到青色键帽或说明上查看功能。左右键切换分页。"),
    )
    CONTROLS = (
        (("菜单遮罩", "overlay"),),
        (("快进速度", "skip_rate"),),
        (("文本速度", "speed"), ("自动等待", "delay"), ("对话框不透明度", "opacity")),
        (("主音量", "master"), ("背景音乐", "bgm"), ("角色语音", "voice"), ("音效", "se")),
        (),
        (),
    )

    def __init__(
        self,
        batch: Batch,
        ui_group: Group,
        width: int,
        height: int,
        font_name: str | None = None,
        font_size: int = 15,
        audio_manager: Any = None,
        window: Any = None,
    ) -> None:
        super().__init__()
        self._batch = batch
        self._group = ui_group
        self._width = width
        self._height = height
        self._font_name = font_name
        self._font_size = font_size
        self._audio = audio_manager
        self._window = window

        self._panel_bg: pyglet.shapes.RoundedRectangle | None = None
        self._fills: dict[str, pyglet.shapes.Rectangle] = {}
        self._age = 0.0
        self.preferences = Preferences()
        self.preview_speaker = "旁白"
        self.preview_text = "在这里预览对白文字与背景的显示效果。"
        self._sliders: dict[str, _Slider] = {}
        self._dragging_slider: str | None = None

        self._fullscreen_btn_rect: pyglet.shapes.RoundedRectangle | None = None
        self._fullscreen_btn_label: pyglet.text.Label | None = None
        self._title_button: pyglet.shapes.RoundedRectangle | None = None
        self._on_title: Callable[[], None] | None = None
        self.page = 0
        self._extras: list[pyglet.shapes.ShapeBase | pyglet.text.Label] = []
        self._keyboard: KeyboardDiagram | None = None
        self._help: pyglet.text.Label | None = None
        self._preview: pyglet.shapes.RoundedRectangle | None = None
        self._hover_tab = -1
        self._tabs: list[pyglet.shapes.Polygon] = []
        self._switches: list[tuple[int, int, str, bool]] = []
        self.on_option: Callable[[str, float], None] | None = None
        self.on_action: Callable[[str], None] | None = None

        # 文本速度回调（由 UIManager 注入）
        self._on_text_speed_change: Callable[[float], None] | None = None
        self._on_overlay_change: Callable[[float], None] | None = None
        self._on_hide_callback: Callable[[], None] | None = None

    def set_text_speed_callback(self, cb: Callable[[float], None]) -> None:
        self._on_text_speed_change = cb

    def set_overlay_callback(self, cb: Callable[[float], None]) -> None:
        """注册回调：设置面板 → 更新菜单遮罩透明度。"""
        self._on_overlay_change = cb

    def set_on_hide_callback(self, cb: Callable[[], None]) -> None:
        """注册回调：面板关闭时回调，用于 re-show 主菜单。"""
        self._on_hide_callback = cb

    # ── 公开方法 ──────────────────────────────────────────

    def show(self, *, on_title: Callable[[], None] | None = None) -> None:
        """只有从剧情进入时提供返回标题操作。"""
        self._on_title = on_title
        self._visible = True
        self._ensure_objects()

    def hide(self) -> None:
        """隐藏设置面板。"""
        self._visible = False
        self.preferences.save()
        self._on_title = None
        self._dragging_slider = None
        self._delete_objects()
        if self._on_hide_callback is not None:
            self._on_hide_callback()

    def select_page(self, index: int) -> None:
        self.page = index % len(self.PAGES)
        self._dragging_slider = None
        self._ensure_objects()

    def _tab_at(self, x: float, y: float) -> int:
        if 568 <= y < 630:
            offset = x - 194 - 25 * (y - 568) / 62
            if 0 <= offset < 176 * len(self.PAGES) and offset % 176 <= 172:
                return int(offset // 176)
        return -1

    def motion(self, x: float, y: float) -> None:
        tab = self._tab_at(x, y)
        if self._hover_tab != tab:
            for i, shape in enumerate(self._tabs):
                shape.color = PAPER if i == self.page else PINK if i == tab else (32, 153, 166)
            self._hover_tab = tab
        help_text = self._keyboard.point(x, y) if self._keyboard else ""
        text = help_text or self.PAGES[tab if tab >= 0 else self.page][2]
        if self._help and self._help.text != text:
            self._help.text = text

    def reset_defaults(self) -> None:
        self.preferences.confirm.update(CONFIRMATIONS)
        for key, value in DEFAULTS.items():
            self._change(key, value)
        if self._window and self._window.fullscreen:
            self._window.set_fullscreen(False)
        self.preferences.fullscreen = False
        self.preferences.save()
        self.select_page(self.page)

    def update(self, dt: float) -> None:
        if not self._visible:
            return
        self._age += dt
        for i, (name, slider) in enumerate(self._sliders.items()):
            t = enter((self._age - .025 * i) / .32)
            ratio = (slider.current - slider.min_val) / (slider.max_val - slider.min_val)
            self._fills[name].width = slider.bar.width * ratio * t
            slider.handle.color = PINK if self._dragging_slider == name else SEA
            slider.label.opacity = slider.value_label.opacity = round(255 * t)

    def handle_click(self, x: float, y: float) -> bool:
        """处理分页、底栏、确认开关、全屏和滑块。

        Returns:
            True 表示事件已消费。
        """
        tab = self._tab_at(x, y)
        if tab >= 0:
            if self.page != tab:
                self.select_page(tab)
            return True
        if 19 <= y <= 63:
            if 784 <= x <= 931:
                self.hide()
                return True
            if self.on_action:
                if 944 <= x <= 1091:
                    self.on_action("reset")
                    return True
                if 1104 <= x <= 1251:
                    self.on_action("quit")
                    return True
        for sx, sy, option, enabled in self._switches:
            if sx <= x <= sx + 103 and sy <= y <= sy + 35:
                self.preferences.confirm[option] = enabled
                self.select_page(self.page)
                return True
        if self._title_button is not None and self._on_title is not None:
            r = self._title_button
            if r.x <= x <= r.x + r.width and r.y <= y <= r.y + r.height:
                self._on_title()
                return True
        # 1. 全屏按钮
        if self._fullscreen_btn_rect is not None:
            r = self._fullscreen_btn_rect
            if r.x <= x <= r.x + r.width and r.y <= y <= r.y + r.height:
                self.toggle_fullscreen()
                return True

        # 2. 滑块拖动柄
        for name, slider in self._sliders.items():
            if slider.hit_handle(x, y):
                self._dragging_slider = name
                return True

        # 3. 滑轨点击（跳到对应位置）
        for name, slider in self._sliders.items():
            if slider.hit_bar(x, y):
                self._dragging_slider = name
                slider.set_value_from_x(x)
                return True

        # 4. 面板外 → 关闭
        if self._panel_bg is not None:
            pb = self._panel_bg
            if not (
                pb.x <= x <= pb.x + pb.width
                and pb.y <= y <= pb.y + pb.height
            ):
                self.hide()
                return True

        return True  # 面板内但未命中任何控件 —— 仍然消费

    def handle_mouse_drag(self, x: float, y: float) -> None:
        """拖动滑块（不做范围判断，松开前持续响应）。"""
        if self._dragging_slider is not None:
            slider = self._sliders.get(self._dragging_slider)
            if slider is not None:
                slider.set_value_from_x(x)

    def handle_mouse_release(self, x: float, y: float) -> None:
        """结束拖动。"""
        self._dragging_slider = None

    def draw(self) -> None:
        """空 —— Batch 自动绘制。"""

    # ── 内部 ──────────────────────────────────────────────

    def _ensure_objects(self) -> None:
        self._delete_objects()

        self._age = 0
        self._hover_tab = -1
        bg = Group(order=-4, parent=self._group)
        base = Group(order=-3, parent=self._group)
        front = Group(order=-2, parent=self._group)
        batch = self._batch

        def text(value, x, y, size=13, color=INK, anchor="left", bold=False):
            item = make_label(value, font_name=self._font_name, x=x, y=y, font_size=size,
                              weight="bold" if bold else "normal", color=(*color, 255),
                              anchor_x=anchor, anchor_y="center", batch=batch, group=self._group)
            self._extras.append(item)
            return item

        def block(x, y, w, h, color, radius=10, group=base):
            shape = pyglet.shapes.RoundedRectangle(x=x, y=y, width=w, height=h, radius=radius,
                                                   color=color, batch=batch, group=group)
            self._extras.append(shape)
            return shape

        self._panel_bg = pyglet.shapes.RoundedRectangle(
            x=8, y=8, width=1264, height=704, radius=8, color=PAPER, batch=batch, group=bg)
        self._extras.append(pyglet.shapes.Rectangle(0, 0, 1280, 720, color=(253, 243, 246),
                                                   batch=batch, group=Group(order=-5, parent=self._group)))
        for i in range(40):
            color = tint((247, 145, 173), (117, 207, 201), i / 39)
            self._extras.append(pyglet.shapes.Rectangle(i*32, 568, 32, 152, color=color,
                                                       batch=batch, group=base))
        text("SYSTEM", 32, 670, 36, WHITE, bold=True)
        text("系 统 设 置", 38, 610, 16, WHITE, bold=True)
        block(330, 647, 755, 53, (255, 248, 250), group=front)
        text("HELP", 349, 674, 12, PINK, bold=True)
        self._help = text(self.PAGES[self.page][2], 421, 674, 12)
        for i, (title, english, _) in enumerate(self.PAGES):
            x = 194 + i*176
            active = i == self.page
            shape = pyglet.shapes.Polygon((x,568),(x+25,630),(x+197,630),(x+172,568),
                color=PAPER if active else (32,153,166), batch=batch, group=front)
            self._tabs.append(shape)
            text(title, x+100, 607, 15, PINK if active else WHITE, "center", True)
            text(english, x+100, 582, 10, PINK if active else WHITE, "center")

        block(8, 8, 1264, 71, (248, 240, 245), 7)
        if self._on_title:
            self._title_button = block(624, 19, 147, 44, SEA)
            text("返回标题", 697, 41, 13, WHITE, "center", True)
        for x, caption, color in [(784, "返回游戏" if self._on_title else "返回菜单", SEA),
                                  (944, "恢复默认", SEA), (1104, "退出游戏", PINK)]:
            block(x, 19, 147, 44, color)
            text(caption, x+73, 41, 13, WHITE, "center", True)
        text("←  →    切换分页        Esc    返回", 39, 41, 12, MUTED)
        if self.page == 5:
            self._keyboard = KeyboardDiagram(batch, self._group)
            text("Shift + F2    快速保存      Shift + F3    快速读取", 46, 130, 12, INK, bold=True)
            text("Alt + Enter    切换全屏", 46, 102, 11, MUTED)
            return

        text(self.PAGES[self.page][0] + "设置", 173, 508, 22, PINK, bold=True)
        text(self.PAGES[self.page][1] + "   /   SETTINGS", 1110, 503, 11, MUTED, "right")
        self._extras.append(pyglet.shapes.Rectangle(170, 472, 940, 2, color=(205, 228, 247), batch=batch, group=base))
        for i, (caption, key) in enumerate(self.CONTROLS[self.page]):
            mn, mx = RANGES.get(key, (0.0, 1.0))
            sy = 403 - 74*i
            self._sliders[key] = self._build_slider(
                caption, 127, sy, 1020, mn, mx, self.preferences.values[key],
                partial(self._change, key))
            bar = self._sliders[key].bar
            self._fills[key] = pyglet.shapes.Rectangle(
                bar.x, bar.y, 0, bar.height, color=(93, 203, 206), batch=batch,
                group=Group(order=1, parent=self._group))
        if self.page == 0:
            text("显示模式", 178, 325, 15)
            self._fullscreen_btn_rect = block(410, 303, 240, 44, SEA)
            self._fullscreen_btn_label = text(
                "全屏: 开" if self._window and self._window.fullscreen else "全屏: 关",
                530, 325, 15, WHITE, "center")
            text("F11   /   Alt + Enter", 683, 325, 13, MUTED)
        if self.page == 4:
            captions = {"save": "覆盖存档", "load": "游戏中读取存档", "quick_save": "快速保存",
                        "quick_load": "快速读取", "title": "返回标题", "quit": "退出游戏",
                        "reset": "恢复默认设置"}
            for i, (option, caption) in enumerate(captions.items()):
                x, y = 181 + 342 * (i % 3), 381 - 112 * (i // 3)
                text(caption, x, y+57, 14, INK, bold=True)
                for enabled, sx in ((True, x), (False, x+110)):
                    selected = self.preferences.confirm[option] == enabled
                    block(sx, y, 103, 35, SEA if selected else (231, 239, 241))
                    text("开启" if enabled else "关闭", sx+51, y+18, 12, WHITE if selected else MUTED, "center")
                    self._switches.append((sx, y, option, enabled))
            text("删除存档始终需要确认", 523, 184, 13, MUTED)
        if self.page == 1:
            text("按住 Ctrl 临时快进，按 F7 开启或停止持续快进。", 178, 315, 15, MUTED)
            text("Shift + F2 快速保存，Shift + F3 快速读取。快速进度独立于手动存档。", 178, 263, 14, MUTED)
        if self.page == 2:
            block(170, 103, 940, 109, (100, 167, 170), 16)
            self._preview = block(192, 117, 896, 81, PAPER, 15, front)
            self._preview.opacity = round(255 * self.preferences.values["opacity"])
            text(self.preview_speaker, 225, 158, 16, PINK, bold=True)
            text(self.preview_text, 290, 158, 15)

    def _build_slider(
        self,
        label_text: str,
        px: int, sy: float, pw: int,
        min_val: float, max_val: float, current: float,
        on_change: Callable[[float], None],
    ) -> _Slider:
        """构建一个滑块（bar + handle + label + value_label）。"""
        label_x = px + pct_x(5, pw)
        bar_x = px + pct_x(28, pw)
        bar_w = int(pw * 0.52)
        bar_h = 5
        handle_w = handle_h = 19

        lbl = make_label(
            label_text, font_name=self._font_name, font_size=self._font_size,
            x=label_x, y=sy + bar_h // 2,
            color=(*INK, 255),
            anchor_y="center",
            batch=self._batch, group=self._group,
        )

        bar = pyglet.shapes.Rectangle(
            x=bar_x, y=sy, width=bar_w, height=bar_h,
            color=(215, 230, 237), batch=self._batch, group=self._group,
        )

        t = (current - min_val) / (max_val - min_val)
        handle_x = int(bar_x + t * bar_w - handle_w / 2)
        handle_y = sy + (bar_h - handle_h) // 2
        handle = pyglet.shapes.RoundedRectangle(
            radius=9,
            x=handle_x, y=handle_y, width=handle_w, height=handle_h,
            color=SEA, batch=self._batch, group=Group(order=2, parent=self._group),
        )

        val_x = bar_x + bar_w + pct_x(6, pw)
        val_lbl = make_label(
            "", font_name=self._font_name, font_size=self._font_size,
            x=val_x, y=sy + bar_h // 2,
            color=(*SEA, 255),
            anchor_y="center",
            batch=self._batch, group=self._group,
        )

        slider = _Slider(
            name=label_text, bar=bar, handle=handle,
            label=lbl, value_label=val_lbl,
            min_val=min_val, max_val=max_val, current=current,
            on_change=on_change,
        )
        slider._update_handle()
        slider._update_label()
        return slider

    def apply_preferences(self, preferences: Preferences) -> None:
        self.preferences = preferences
        for key, value in preferences.values.items():
            self._change(key, value)
        if self._window is not None and self._window.fullscreen != preferences.fullscreen:
            self._window.set_fullscreen(preferences.fullscreen)

    def _change(self, key: str, value: float) -> None:
        self.preferences.values[key] = value
        if key == "speed":
            if self._on_text_speed_change:
                self._on_text_speed_change(value)
        elif key == "overlay":
            if self._on_overlay_change:
                self._on_overlay_change(value)
        elif key in ("opacity", "delay", "skip_rate"):
            if key == "opacity" and self._preview:
                self._preview.opacity = round(value * 255)
            if self.on_option:
                self.on_option(key, value)
        elif self._audio is not None:
            self._audio.set_volume(key, value)

    def toggle_fullscreen(self) -> None:
        if self._window is not None:
            self._window.set_fullscreen(not self._window.fullscreen)
            self.preferences.fullscreen = self._window.fullscreen
            self.preferences.save()
            if self._fullscreen_btn_label:
                self._fullscreen_btn_label.text = (
                    "全屏: 开" if self._window.fullscreen else "全屏: 关"
                )

    def _delete_objects(self) -> None:
        for slider in self._sliders.values():
            slider.delete()
        self._sliders.clear()
        if self._keyboard:
            self._keyboard.delete()
            self._keyboard = None
        for obj in (*self._fills.values(), *self._extras, *self._tabs, self._panel_bg):
            if obj is not None:
                obj.delete()
        self._fills.clear()
        self._extras.clear()
        self._tabs.clear()
        self._switches.clear()
        self._help = None
        self._preview = None
        self._panel_bg = None
        self._fullscreen_btn_rect = None
        self._fullscreen_btn_label = None
        self._title_button = None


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
            batch, Group(order=4, parent=ui_group), width, height, font_name=font_name,
            audio_manager=audio_manager, window=window,
        )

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
            if self.dialog._box is not None:
                self.dialog._box.opacity = self.dialog.box_alpha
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
        if self.dialog.visible and not self.backlog.visible:
            self.dialog.hover_tool(self.dialog.tool_at(x, y))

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
        if self.choice.visible and self.dialog.tool_at(x, y) < 0:
            self.choice.handle_click(x, y)
            return
        if self.dialog.visible:
            tool = self.dialog.tool_at(x, y)
            if tool == 0:
                self.dialog.toggle_auto()
            elif tool == 1:
                self.backlog.show(self.dialog.history_with_current())
            elif tool == 2:
                self.show_story_settings()
            elif tool >= 4:
                self._event_bus.emit("story_menu", mode=("save", "load")[tool-4])
            elif tool == 3:
                self._concealed = True
                self.dialog.conceal()
            else:
                self.dialog.auto = False
                self.dialog.hover_tool(-1)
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
        if not self.choice.visible and symbol in (_key.SPACE, _key.ENTER):
            if not self.restore_dialog() and self.dialog.visible:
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
                # 确认当前选项 —— 获取选中项的位置并模拟点击
                if self.choice._buttons:
                    idx = max(0, self.choice._selected_index, self.choice._hover_index)
                    if 0 <= idx < len(self.choice._buttons):
                        rect, _ = self.choice._buttons[idx]
                        cx = rect.x + rect.width / 2
                        cy = rect.y + rect.height / 2
                        self.choice.handle_click(cx, cy)

    def _on_scroll(self, **kwargs: Any) -> None:
        dy = float(kwargs.get("scroll_y", 0))
        if self.settings.visible:
            return
        if self.backlog.visible:
            self.backlog.handle_scroll(dy)
        elif self.dialog.visible and not self.choice.visible and dy > 0:
            self.backlog.show(self.dialog.history_with_current())
