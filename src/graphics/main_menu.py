"""标题界面桥接游戏事件、项目 UI 以及 pyglet 逻辑坐标。"""
from __future__ import annotations

import runpy
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from pyglet.graphics import Batch, Group

from core.events import EventBus
from ui import Label, Rect, UIEvent, UIRuntime
from .ui_renderer import PygletRenderer

if TYPE_CHECKING:
    from systems.resource import ResourceManager


_ACTIONS = {
    "new_game": "开始游戏", "load_game": "读取存档", "cg_gallery": "CG 画廊",
    "music_room": "音乐欣赏", "character_viewer": "立绘鉴赏",
    "settings": "设置", "quit": "退出游戏",
}


def default_menu() -> dict[str, object]:
    """无项目 UI 的通用菜单，也走同一个字典构建入口。"""
    return {
        "type": "Panel",
        "style": {"background": "#DBEFF1"},
        "children": [
            {"type": "Image", "props": {"src": {"bind": "backgrounds"}}},
            {"type": "Label", "props": {"text": {"bind": "title"}, "size": 26},
             "style": {"height": 154}},
            {"type": "Label", "props": {"text": {"bind": "subtitle"}},
             "style": {"y": 98, "height": 50}},
            {"type": "Container", "layout": {"type": "Vertical", "gap": 11},
             "style": {"x": "35%", "y": 177, "width": "30%", "height": 388},
             "props": {"keep_focus": True},
             "children": [
                 {"type": "Button", "props": {"text": text},
                  "style": {"height": 46, "radius": 18}, "events": {"click": action}}
                 for action, text in _ACTIONS.items()
             ]},
            {"type": "Label", "id": "notice", "props": {"text": ""},
             "style": {"y": 640, "height": 50}},
        ],
    }


class MainMenu:
    def __init__(
        self, batch: Batch, ui_group: Group, width: int, height: int,
        resource_manager: ResourceManager | None = None, event_bus: EventBus | None = None,
        story_title: str = "Visual Novel", subtitle: str = "",
        backgrounds: tuple[str, ...] = (), layout: str | None = None, module: Path | None = None,
    ) -> None:
        self._event_bus = event_bus
        self._canvas = Rect(0, 0, width, height)
        self._layout = layout
        self._values: dict[str, object] = {
            "title": story_title, "subtitle": subtitle,
            "backgrounds": backgrounds, "overlay": .55,
        }
        self.ui = UIRuntime(PygletRenderer(batch, ui_group, height, resource_manager), resource_manager)
        for action in _ACTIONS:
            self.ui.actions.register(action, partial(self._select, action))
        if module is not None:
            # 只执行项目显式指定的可信扩展，JSON 仅查找注册名。
            if not module.is_file():
                raise FileNotFoundError(module)
            register = runpy.run_path(str(module)).get("register")
            if not callable(register):
                raise ValueError(f"{module} 缺少 register(ui) 函数")
            register(self.ui)
        self._notice_time = 0.
        self._default_notice = ""

    @property
    def visible(self) -> bool:
        return bool(self.ui.nodes)

    def _select(self, tag: str, event: UIEvent) -> None:
        if self._event_bus:
            parent = event.target.parent
            index = parent.children.index(event.target) if parent else 0
            self._event_bus.emit("menu_select", tag=tag, index=index)

    def show(self) -> None:
        root = (self.ui.load(self._layout, **self._values) if self._layout
                else self.ui.build(default_menu(), **self._values))
        self.ui.show(root, self._canvas)
        self._notice_time = 0.
        notice = self.ui.by_id.get("notice")
        if isinstance(notice, Label):
            self._default_notice = notice.text

    def hide(self) -> None:
        self.ui.hide()

    def update(self, dt: float) -> None:
        if self._notice_time > 0:
            self._notice_time -= dt
            notice = self.ui.by_id.get("notice")
            if self._notice_time <= 0 and isinstance(notice, Label):
                notice.set_text(self._default_notice)
        self.ui.update(dt)

    def show_notice(self, message: str) -> None:
        notice = self.ui.by_id.get("notice")
        if isinstance(notice, Label):
            notice.set_text(message)
            self._notice_time = 2.5

    def set_overlay_opacity(self, value: float) -> None:
        self._values["overlay"] = value
        self.ui.set_value("overlay", value)

    def handle_click(self, x: float, y: float) -> None:
        self.ui.activate(x, self._canvas.height-y)

    def handle_mouse_motion(self, x: float, y: float) -> None:
        self.ui.motion(x, self._canvas.height-y)

    def handle_key(self, symbol: int) -> None:
        from pyglet.window import key
        if symbol in (key.UP, key.DOWN):
            self.ui.step(-1 if symbol == key.UP else 1)
        elif symbol in (key.ENTER, key.SPACE):
            self.ui.activate()
