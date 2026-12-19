"""
Main Menu — 视觉主菜单
=======================
标题画面的图形化交互按钮，替代脚本驱动的 @choice 文本选项。

背景图 + 标题文字 + 7 个悬停高亮按钮 + 键盘导航。
"""

from __future__ import annotations

import logging
from math import sin, cos, pi
from .spring import INK, MUTED, SEA, PINK, WHITE, approach, enter, tint
from typing import Any, TypedDict

import pyglet.shapes
import pyglet.text
from pyglet.graphics import Batch, Group

from core.events import EventBus

logger = logging.getLogger(__name__)


_MENU_ITEMS: list[tuple[str, str]] = [
    ("开始游戏", "new_game"),
    ("继续游戏", "load_game"),
    ("CG 画廊", "cg_gallery"),
    ("音乐欣赏", "music_room"),
    ("立绘鉴赏", "character_viewer"),
    ("设置", "settings"),
    ("退出游戏", "quit"),
]

_EN = ("START", "CONTINUE", "GALLERY", "MUSIC", "CHARACTER", "CONFIG", "EXIT")
_ICONS = ("\ue768", "\ue8e5", "\ueb9f", "\ue8d6", "\ue77b", "\ue713", "\ue7e8")


class _Button(TypedDict):
    rect: pyglet.shapes.RoundedRectangle
    label: pyglet.text.Label
    accent: pyglet.text.Label
    english: pyglet.text.Label
    shadow: pyglet.shapes.RoundedRectangle
    tag: str
    hover: float


class MainMenu:
    """标题画面主菜单。

    在 TITLE 状态下由 Game 直接驱动，不使用脚本系统。
    按钮命中时通过 event_bus 发出 ``"menu_select"`` 事件。
    """

    def __init__(
        self,
        batch: Batch,
        ui_group: Group,
        width: int,
        height: int,
        resource_manager: Any = None,
        event_bus: EventBus | None = None,
        font_name: str | None = "Microsoft YaHei",
        story_title: str = "春日来信",
        subtitle: str = "L E T T E R S    I N    B L O O M",
    ) -> None:
        self._batch = batch
        self._group = ui_group
        self._width = width
        self._height = height
        self._rm = resource_manager
        self._event_bus = event_bus
        self._font_name = font_name
        self._story_title = story_title
        self._subtitle = subtitle
        self._visible = False

        # 按钮状态
        self._selected_index: int = -1
        self._hover_index: int = -1
        self._buttons: list[_Button] = []

        # pyglet 对象
        self._veil: pyglet.shapes.Rectangle | None = None
        self._clock = 0.0
        self._petals: list[pyglet.shapes.Ellipse] = []
        self._logo: list[pyglet.text.Label | pyglet.shapes.ShapeBase] = []
        self._overlay_opacity = 140
        self._overlay: pyglet.shapes.Rectangle | None = None
        self._strips: list[pyglet.shapes.Rectangle] = []
        self._subtitle_label: pyglet.text.Label | None = None
        self._notice_time = 0.0
        self._version_label: pyglet.text.Label | None = None

    # ── 生命周期 ──────────────────────────────────────────

    def show(self) -> None:
        """显示主菜单。"""
        self._visible = True
        self._selected_index = -1
        self._hover_index = -1
        self._build_ui()

    def hide(self) -> None:
        """隐藏主菜单并清理所有 UI 对象。"""
        self._visible = False
        self._delete_ui()

    def update(self, dt: float) -> None:
        if not self._visible:
            return
        if self._notice_time > 0 and self._version_label:
            self._notice_time -= dt
            if self._notice_time <= 0:
                self._version_label.text = "Visual Novel Engine   /   v2.5"
        self._clock += dt
        t = self._clock
        focus = max(self._hover_index, self._selected_index, 0)
        for i, btn in enumerate(self._buttons):
            amount = approach(btn["hover"], focus == i, dt)
            appear = enter((t - i * 0.045) / 0.38)
            if amount == btn["hover"] and t - dt > 0.7:
                continue
            btn["hover"] = amount
            x = round(self._width * 0.079 + 15 * amount - 44 * (1 - appear))
            rect = btn["rect"]
            rect.x = btn["shadow"].x = x
            rect.color = tint(WHITE, PINK, amount)
            rect.opacity = round((221 + 34 * amount) * appear)
            btn["shadow"].opacity = round(34 * appear)
            for label, offset, base in ((btn["label"], 64, INK), (btn["accent"], 32, SEA),
                                        (btn["english"], rect.width - 23, MUTED)):
                label.x = x + offset
                label.color = (*tint(base, WHITE, amount), round(255 * appear))

        for i, petal in enumerate(self._petals):
            phase = i * 2.4 + t * (0.7 + i % 4 * 0.13)
            petal.x = (i * 273 + 42 * sin(phase) - t * (19 + i % 6)) % (self._width + 64) - 32
            petal.y = (i * 157 - t * (27 + i % 5 * 7)) % (self._height + 60) - 30
            petal.rotation = 42 * sin(phase) + t * 31
            petal.opacity = round(135 + 85 * cos(phase))
        if self._veil and self._veil.opacity:
            self._veil.opacity = round(255 * (1 - enter(t / 0.65)))

    def show_notice(self, message: str) -> None:
        if self._version_label:
            self._version_label.text = message
            self._notice_time = 2.5

    def set_overlay_opacity(self, value: float) -> None:
        """设置背景遮罩透明度。value 范围 [0.0, 1.0]。"""
        self._overlay_opacity = int(value * 255)
        if self._overlay is not None:
            self._overlay.opacity = self._overlay_opacity
        for n, strip in enumerate(self._strips):
            strip.opacity = round(self._overlay_opacity * (1 - n / 48) ** 2)

    def draw(self) -> None:
        """空 —— Batch 自动绘制。"""

    # ── 输入 ──────────────────────────────────────────────

    def handle_click(self, x: float, y: float) -> None:
        """鼠标点击 —— 命中按钮则发出 menu_select。"""
        for i, btn in enumerate(self._buttons):
            rect = btn.get("rect")
            if rect is None:
                continue
            if rect.x <= x <= rect.x + rect.width and rect.y <= y <= rect.y + rect.height:
                self._select(i)
                return

    def handle_mouse_motion(self, x: float, y: float) -> None:
        """鼠标移动 —— 更新悬停索引。"""
        self._hover_index = -1
        self._selected_index = -1
        for i, btn in enumerate(self._buttons):
            rect = btn.get("rect")
            if rect is None:
                continue
            if rect.x <= x <= rect.x + rect.width and rect.y <= y <= rect.y + rect.height:
                self._hover_index = i
                return

    def handle_key(self, symbol: int) -> None:
        """键盘上下导航。"""
        import pyglet.window
        k = pyglet.window.key
        if symbol in (k.UP, k.DOWN):
            self._hover_index = -1
        if symbol == k.UP:
            self._selected_index = max(0, self._selected_index - 1)
        elif symbol == k.DOWN:
            self._selected_index = min(len(_MENU_ITEMS) - 1, self._selected_index + 1)
        elif symbol in (k.ENTER, k.SPACE):
            self._select(max(0, self._hover_index, self._selected_index))

    # ── 内部 ──────────────────────────────────────────────

    def _select(self, index: int) -> None:
        """选中某个按钮：发出 menu_select 事件。"""
        if 0 <= index < len(_MENU_ITEMS):
            tag = _MENU_ITEMS[index][1]
            logger.info("主菜单选择: %s", tag)
            if self._event_bus:
                self._event_bus.emit("menu_select", tag=tag, index=index)

    def _build_ui(self) -> None:
        """构建标题文字 + 按钮。"""
        self._delete_ui()

        self._clock = 0.0
        w, h = self._width, self._height
        batch = self._batch
        layers = [Group(order=i, parent=self._group) for i in range(8)]
        # 只在菜单一侧铺浅色薄雾，保留右侧插画的饱和度。
        self._overlay = pyglet.shapes.Rectangle(
            x=0, y=0, width=w * 0.28, height=h, color=WHITE, batch=batch, group=layers[0])
        self._overlay.opacity = self._overlay_opacity
        for n in range(48):
            strip = pyglet.shapes.Rectangle(
                w * 0.28 + n * 6, 0, 6, h, color=WHITE, batch=batch, group=layers[0])
            strip.opacity = round(self._overlay_opacity * (1 - n / 48) ** 2)
            self._strips.append(strip)
        for i in range(23):
            petal = pyglet.shapes.Ellipse(0, 0, 4 + i % 6, 2 + i % 3,
                color=(255, 175 + i % 4 * 13, 209), batch=batch, group=layers[1])
            self._petals.append(petal)

        cx = round(w * 0.2)
        if len(self._story_title) != 4:
            self._logo.append(pyglet.text.Label(
                self._story_title, x=cx, y=h-117, font_name="KaiTi",
                font_size=min(62, 255 / max(1, len(self._story_title))), weight="bold",
                anchor_x="center", anchor_y="center", color=(*SEA, 255),
                batch=batch, group=layers[4]))
        for i, char in enumerate(self._story_title if len(self._story_title) == 4 else ""):
            x = cx + (-131, -48, 34, 120)[i]
            y = h - (120, 129, 112, 105)[i]
            for dx, dy, color in [(0, -5, (174, 205, 221)), (-3, 0, WHITE), (3, 0, WHITE),
                                  (0, -3, WHITE), (0, 3, WHITE), (0, 0, PINK if i < 2 else SEA)]:
                self._logo.append(pyglet.text.Label(
                    char, x=x + dx, y=y + dy, font_name="KaiTi", font_size=(76, 59, 70, 74)[i],
                    weight="bold", anchor_x="center", anchor_y="center",
                    color=(*color, 255), batch=batch, group=layers[4 if not dx and not dy else 3]))
        for x, y, radius in [(cx - 45, h - 76, 10), (cx + 169, h - 139, 7)]:
            for i in range(5):
                a = 2 * pi * i / 5
                shape = pyglet.shapes.Ellipse(x + radius * cos(a), y + radius * sin(a),
                    radius * .94, radius * .61, color=(255, 150, 181), batch=batch, group=layers[5])
                shape.rotation = -72 * i
                self._logo.append(shape)
            self._logo.append(pyglet.shapes.Circle(x, y, radius * .4,
                color=(255, 218, 120), batch=batch, group=layers[5]))
        self._subtitle_label = pyglet.text.Label(
            self._subtitle, font_name="Georgia", font_size=12,
            x=cx, y=h - 192, color=(*INK, 255), anchor_x="center", anchor_y="center",
            batch=batch, group=layers[4])
        for x in (cx - 166, cx + 125):
            self._logo.append(pyglet.shapes.Rectangle(x, h - 192, 41, 1,
                color=PINK, batch=batch, group=layers[4]))

        for i, (text, tag) in enumerate(_MENU_ITEMS):
            x, y = int(w * .079), h - 275 - 57 * i
            width = round(w * .235)
            shadow = pyglet.shapes.RoundedRectangle(x, y - 3, width, 46, 23,
                color=INK, batch=batch, group=layers[2])
            rect = pyglet.shapes.RoundedRectangle(x=x, y=y, width=width, height=46,
                radius=23, color=WHITE, batch=batch, group=layers[3])
            rect.opacity = shadow.opacity = 0
            label = pyglet.text.Label(text, font_name=self._font_name, font_size=15,
                weight="bold", anchor_y="center", y=y + 23, batch=batch, group=layers[4])
            icon = pyglet.text.Label(_ICONS[i], font_name="Segoe MDL2 Assets", font_size=15,
                anchor_x="center", anchor_y="center", y=y + 23, batch=batch, group=layers[4])
            english = pyglet.text.Label(_EN[i], font_name="Segoe UI", font_size=10,
                weight="bold", anchor_x="right", anchor_y="center", y=y + 23,
                batch=batch, group=layers[4])
            self._buttons.append(dict(rect=rect, shadow=shadow, label=label, accent=icon,
                                      english=english, tag=tag, hover=float(i == 0)))
        self._version_label = pyglet.text.Label(
            "Visual Novel Engine   /   v2.5", font_name="Segoe UI", font_size=10,
            x=cx, y=31, color=(*INK, 255), anchor_x="center", batch=batch, group=layers[4])
        self._veil = pyglet.shapes.Rectangle(0, 0, w, h, color=WHITE, batch=batch, group=layers[7])
        self._logo.append(self._veil)
        self.update(0.0)

    def _delete_ui(self) -> None:
        """删除所有 UI 对象。"""
        for obj in (self._overlay, self._subtitle_label, self._version_label):
            if obj is not None:
                obj.delete()
        self._overlay = None
        self._veil = None
        self._subtitle_label = None
        self._version_label = None
        for obj in [*self._petals, *self._logo, *self._strips]:
            obj.delete()
        self._strips.clear()
        self._petals.clear()
        self._logo.clear()
        for btn in self._buttons:
            for key in ("rect", "label", "accent", "shadow", "english"):
                obj = btn.get(key)
                if obj is not None:
                    obj.delete()
        self._buttons.clear()
        self._selected_index = -1
        self._hover_index = -1
