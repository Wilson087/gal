"""系统设置的组件和偏好适配。输入、布局与绘制交给 UIRuntime。"""
from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING, Protocol

from pyglet.graphics import Batch, Group

from systems.preferences import CONFIRMATIONS, DEFAULTS, RANGES, Preferences
from ui import Absolute, Button, Component, Container, Fill, Grid, Polygon, Rect, Text, UIEvent, UIRuntime, color
from .keyboard import KeyboardDiagram
from .spring import INK, PAPER, PINK, SEA, WHITE
from .ui_renderer import PygletRenderer

if TYPE_CHECKING:
    from systems.resource import ResourceManager


class VolumeControl(Protocol):
    def set_volume(self, channel: str, volume: float) -> None: ...


class Display(Protocol):
    @property
    def fullscreen(self) -> bool: ...
    def set_fullscreen(self, fullscreen: bool) -> None: ...


class SettingsPage(Container):
    def __init__(self, title: str, english: str, help: str, heading: bool = True):
        super().__init__()
        self.title, self.english, self.help, self.heading = title, english, help, heading

    def draw(self) -> Iterable[Text | Fill]:
        if self.heading:
            b = self.bounds
            yield Text(self.title+"设置", b.x, b.y+30, PINK, 22, align="left", bold=True)
            yield Text(self.english+"   /   SETTINGS", b.x+b.width, b.y+35, (82,114,143), 11, align="right")
            yield Fill(Rect(b.x, b.y+68, b.width, 2), (205,228,247))


class SettingsTab(Button):
    def __init__(self, page: SettingsPage, index: int):
        super().__init__()
        self.page = page
        self.index = index

    def hit_test(self, x: float, y: float) -> bool:
        b = self.bounds
        offset = 25 * (1 - (y-b.y)/max(1, b.height))
        return b.y <= y < b.y+b.height and b.x+offset <= x < b.x+offset+b.width

    def draw(self) -> Iterable[Polygon | Text]:
        b = self.bounds
        active = self.page.visible
        bg = PAPER if active else PINK if self.focused else SEA
        fg = PINK if active else WHITE
        x, y, w, h = b.x, b.y, b.width, b.height
        yield Polygon(((x,y+h), (x+25,y), (x+w+25,y), (x+w,y+h)), bg)
        yield Text(self.page.title, x+w/2+12, y+23, fg, 15, bold=True)
        yield Text(self.page.english, x+w/2+12, y+48, fg, 10)


class TabStrip(Container):
    """每个 SettingsPage 对应一个标签，顺序由布局中的页面顺序决定。"""


class DialoguePreview(Component):
    def __init__(self, speaker: str, text: str, opacity: float,
                 background: str = "#64A7AA"):
        super().__init__()
        self.speaker, self.text, self.opacity = speaker, text, opacity
        self.background = color(background)

    def on_binding(self, prop: str, value: object) -> None:
        if prop == "opacity" and isinstance(value, (int, float)):
            self.opacity = value

    def draw(self) -> Iterable[Fill | Text]:
        b = self.bounds
        yield Fill(b, self.background, 16)
        yield Fill(Rect(b.x+22,b.y+14,b.width-44,b.height-28), PAPER, 15, round(self.opacity*255))
        yield Text(self.speaker, b.x+55, b.y+b.height/2, PINK, 16, align="left", bold=True)
        yield Text(self.text, b.x+120, b.y+b.height/2, INK, 15, align="left")


class SettingsPanel:
    def __init__(self, batch: Batch, ui_group: Group, width: int, height: int,
                 audio_manager: VolumeControl | None = None, window: Display | None = None) -> None:
        self._canvas = Rect(0, 0, width, height)
        self._audio = audio_manager
        self._window = window
        self._layout: str | None = None
        self._renderer = PygletRenderer(batch, ui_group, height, None)
        self.ui = UIRuntime(self._renderer)
        self.page = 0
        self.pages: list[SettingsPage] = []
        self.preferences = Preferences()
        self.preview_speaker = "旁白"
        self.preview_text = "在这里预览对白文字与背景的显示效果。"
        self._on_title: Callable[[], None] | None = None
        self._on_text_speed_change: Callable[[float], None] | None = None
        self._on_overlay_change: Callable[[float], None] | None = None
        self._on_hide_callback: Callable[[], None] | None = None
        self.on_option: Callable[[str, float], None] | None = None
        self.on_action: Callable[[str], None] | None = None
        for cls in (TabStrip, SettingsPage, SettingsTab, DialoguePreview, KeyboardDiagram):
            self.ui.components.register(cls.__name__, cls)
        actions = self.ui.actions
        actions.register("preference", self._write)
        actions.register("help", self._help)
        actions.register("fullscreen", lambda event: self.toggle_fullscreen())
        actions.register("back", lambda event: self.hide())
        actions.register("title", lambda event: self._on_title and self._on_title())
        actions.register("reset", lambda event: self.on_action and self.on_action("reset"))
        actions.register("quit", lambda event: self.on_action and self.on_action("quit"))

    def configure(self, resources: ResourceManager, layout: str | None,
                  register: Callable[[UIRuntime], None] | None) -> None:
        self.ui.resources = resources
        self._layout = layout
        self._renderer.resources = resources
        if layout and register:
            register(self.ui)

    @property
    def visible(self) -> bool:
        return bool(self.ui.nodes)

    def set_bgm_volume(self, value: float) -> None:
        """音乐鉴赏与声音设置共用同一份偏好，拖动结束或关闭时再写盘。"""
        self._change("bgm", value)

    def set_text_speed_callback(self, cb: Callable[[float], None]) -> None:
        self._on_text_speed_change = cb

    def set_overlay_callback(self, cb: Callable[[float], None]) -> None:
        self._on_overlay_change = cb

    def set_on_hide_callback(self, cb: Callable[[], None]) -> None:
        self._on_hide_callback = cb

    def _fullscreen_text(self) -> str:
        return "全屏: 开" if self._window and self._window.fullscreen else "全屏: 关"

    def show(self, *, on_title: Callable[[], None] | None = None) -> None:
        from .settings_default import default_settings
        self._on_title = on_title
        values: dict[str, object] = dict(self.preferences.values)
        values.update({f"limits.{k}": v for k, v in RANGES.items()})
        values.update({f"confirm.{k}": v for k, v in self.preferences.confirm.items()})
        values["help"] = ""
        values["read_only_skip"] = self.preferences.read_only_skip
        values.update(speaker=self.preview_speaker, preview=self.preview_text,
                      fullscreen=self._fullscreen_text(), back="返回游戏" if on_title else "返回菜单")
        root = (self.ui.load(self._layout, **values) if self._layout
                else self.ui.build(default_settings(), **values))
        if not isinstance(root, Container):
            raise ValueError("设置页需要容器根节点")
        self.pages = [n for n in root.children if isinstance(n, SettingsPage)]
        strips = [n for n in root.children if isinstance(n, TabStrip)]
        if not self.pages or len(strips) != 1:
            raise ValueError("设置根容器需要一个 TabStrip 和至少一个 SettingsPage")
        self.page %= len(self.pages)
        if isinstance(strips[0].layout, Absolute):
            strips[0].layout = Grid(len(self.pages), gap=4)
        for i, page in enumerate(self.pages):
            page.visible = i == self.page
            tab = SettingsTab(page, i)
            tab.events["click"] = self._tab_click
            tab.events["enter"] = self._help
            tab.events["leave"] = self._help
            strips[0].add(tab)
        for item in root.children:
            if item.id == "return_title":
                item.visible = on_title is not None
        self.ui.show(root, self._canvas)
        self.ui.set_value("help", self.pages[self.page].help)
        self.ui.update(0)

    def _tab_click(self, event: UIEvent) -> None:
        if isinstance(event.target, SettingsTab):
            self.select_page(event.target.index)

    def _help(self, event: UIEvent) -> None:
        text = self.pages[self.page].help
        if event.kind == "enter" and isinstance(event.target, SettingsTab):
            text = event.target.page.help
        elif isinstance(event.value, str) and event.value:
            text = event.value
        self.ui.set_value("help", text)

    def select_page(self, index: int) -> None:
        if not self.visible:
            return
        self.page = index % len(self.pages)
        for i, page in enumerate(self.pages):
            page.visible = i == self.page
        self.ui.relayout(self._canvas)
        self.ui.set_value("help", self.pages[self.page].help)
        self.ui.update(0)

    def dispose(self) -> None:
        self.preferences.save()
        self.ui.hide()
        self.pages.clear()
        self._on_title = None

    def hide(self) -> None:
        if self.visible:
            self.dispose()
            if self._on_hide_callback:
                self._on_hide_callback()

    def update(self, dt: float) -> None:
        self.ui.update(dt)

    def motion(self, x: float, y: float) -> None:
        self.ui.motion(x, self._canvas.height-y)

    def handle_click(self, x: float, y: float) -> bool:
        top = self._canvas.height-y
        if self.ui.nodes and not self.ui.nodes[0].bounds.contains(x, top):
            self.hide()
        else:
            self.ui.press(x, top)
        return True

    def handle_mouse_drag(self, x: float, y: float) -> None:
        self.ui.drag(x, self._canvas.height-y)

    def handle_mouse_release(self, x: float, y: float) -> None:
        self.cancel_drag()

    def cancel_drag(self) -> None:
        self.ui.cancel_drag()

    def reset_defaults(self) -> None:
        self.preferences.confirm.update(CONFIRMATIONS)
        self.preferences.values.update(DEFAULTS)
        self.preferences.read_only_skip = False
        self.preferences.fullscreen = False
        self.apply_preferences(self.preferences)
        self.preferences.save()

    def apply_preferences(self, preferences: Preferences) -> None:
        self.preferences = preferences
        self.ui.set_value("read_only_skip", preferences.read_only_skip)
        for key, value in preferences.values.items():
            self._change(key, value)
        for key, enabled in preferences.confirm.items():
            self.ui.set_value("confirm." + key, enabled)
        if self._window is not None and self._window.fullscreen != preferences.fullscreen:
            self._window.set_fullscreen(preferences.fullscreen)
        self.ui.set_value("fullscreen", self._fullscreen_text())

    def _write(self, event: UIEvent) -> None:
        key = event.target.bindings["value"]
        value = event.value
        if key == "read_only_skip" and isinstance(value, bool):
            self.preferences.read_only_skip = value
            self.ui.set_value(key, value)
        elif key.startswith("confirm.") and isinstance(value, bool):
            self.preferences.confirm[key.removeprefix("confirm.")] = value
            self.ui.set_value(key, value)
        elif key in DEFAULTS and isinstance(value, (int, float)):
            self._change(key, value)

    def _change(self, key: str, value: float) -> None:
        self.preferences.values[key] = value
        self.ui.set_value(key, value)
        if key == "speed":
            if self._on_text_speed_change:
                self._on_text_speed_change(value)
        elif key == "overlay":
            if self._on_overlay_change:
                self._on_overlay_change(value)
        elif key in ("opacity", "delay", "skip_rate"):
            if self.on_option:
                self.on_option(key, value)
        elif self._audio is not None:
            self._audio.set_volume(key, value)

    def toggle_fullscreen(self) -> None:
        if self._window is not None:
            self._window.set_fullscreen(not self._window.fullscreen)
            self.preferences.fullscreen = self._window.fullscreen
            self.preferences.save()
            self.ui.set_value("fullscreen", self._fullscreen_text())
