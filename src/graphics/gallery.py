"""CG 画廊及角色鉴赏。曲库继续从原模块入口导出。"""
from __future__ import annotations

from datetime import datetime
import logging
from pathlib import Path
from typing import TYPE_CHECKING

import pyglet.image
from pyglet.graphics import Batch, Group
from pyglet.window import key

from ui import ImageViewer, UIEvent, VirtualList
from .dialogue import StoryLayer
from .music import MusicRoom as MusicRoom

if TYPE_CHECKING:
    from core.events import EventBus
    from systems.resource import ResourceManager

logger = logging.getLogger(__name__)


class Gallery(StoryLayer):
    def __init__(self, batch: Batch, ui_group: Group, width: int, height: int,
                 resource_manager: ResourceManager, config_path: str):
        super().__init__(batch, ui_group, width, height, None)
        self._rm, self._config_path = resource_manager, config_path
        self.configure(resource_manager, None, None)
        self.ui.actions.register("reset", lambda event: self.reset_view())

    def set_image(self, path: str) -> None:
        viewer = self.ui.by_id.get("viewer")
        if isinstance(viewer, ImageViewer) and path:
            image = self._rm.get_image(path)
            if image is not None:
                viewer.aspect = image.width / image.height
        self.ui.set_value("image", path)

    def reset_view(self) -> None:
        viewer = self.ui.by_id.get("viewer")
        if isinstance(viewer, ImageViewer):
            viewer.reset()

    def listing(self, name: str) -> VirtualList:
        view = self.ui.by_id.get(name)
        if not isinstance(view, VirtualList):
            raise ValueError(f"鉴赏布局缺少列表 {name}")
        return view

    def update(self, dt: float) -> None:
        self.ui.update(dt)

    def handle_click(self, x: float, y: float) -> bool:
        return self.ui.press(x, self._canvas.height-y)

    def handle_scroll(self, dy: float, x: float, y: float) -> None:
        self.ui.scroll(x, self._canvas.height-y, dy)

    def handle_key(self, symbol: int, shift: bool) -> None:
        if symbol in (key.TAB, key.UP, key.DOWN):
            self.ui.step(-1 if symbol == key.UP or (symbol == key.TAB and shift) else 1, wrap=True)
        elif symbol in (key.ENTER, key.NUM_ENTER, key.SPACE):
            self.ui.activate()
        elif symbol == key.HOME:
            self.reset_view()

    def hide(self) -> None:
        self.ui.hide()


class CGGallery(Gallery):
    def __init__(self, batch: Batch, ui_group: Group, width: int, height: int,
                 resource_manager: ResourceManager, flags: dict[str, bool], config_path: str,
                 event_bus: EventBus | None = None):
        super().__init__(batch, ui_group, width, height, resource_manager, config_path)
        self._flags = flags
        self._cg_list: list[dict[str, str]] = []
        self._available: list[int] = []
        self._index: int | None = None
        self.ui.actions.register("open", self._open)
        self.ui.actions.register("previous", lambda event: self.navigate(-1))
        self.ui.actions.register("next", lambda event: self.navigate(1))
        self.ui.actions.register("grid", self._grid)

    def _grid(self, event: UIEvent) -> None:
        self.handle_exit()

    def load_config(self) -> None:
        try:
            items = self._rm.read_json(self._config_path).get("cgs", [])
            if not isinstance(items, list):
                raise ValueError("cgs 需要列表")
            self._cg_list = [c for c in items if isinstance(c, dict) and all(
                isinstance(c.get(k, ""), str) for k in ("title", "thumbnail", "full", "unlock_flag"))]
        except (ValueError, OSError) as exc:
            logger.warning("CG 配置加载失败: %s", exc)
            self._cg_list = []

    def show(self) -> None:
        from .gallery_default import default_cg
        self._available.clear()
        self._index = None
        items = []
        for i, cg in enumerate(self._cg_list):
            flag = cg.get("unlock_flag")
            unlocked = not flag or self._flags.get(flag, False)
            if unlocked:
                self._available.append(i)
            items.append(dict(thumb=(cg.get("thumbnail") or cg.get("full", "")) if unlocked else "",
                              caption=cg.get("title", "") if unlocked else f"CG  {i+1:02d}   ·   未解锁",
                              unlocked=unlocked))
        values = dict(items=items, count=f"已解锁   {len(self._available)}  /  {len(items)}",
                      image="", title="", hint="暂无 CG" if not items else "点击已解锁的画面查看大图",
                      grid=True, full=False, multiple=len(self._available)>1)
        root = (self.ui.load(self._layout, **values) if self._layout
                else self.ui.build(default_cg(), **values))
        self.ui.show(root, self._canvas)

    def _open(self, event: UIEvent) -> None:
        self.display(self.listing("cards").index_of(event.target))

    def display(self, index: int) -> None:
        if index not in self._available:
            return
        path = self._cg_list[index].get("full", "")
        if not path or self._rm.get_image(path) is None:
            self.ui.set_value("title" if self._index is not None else "hint", "图片不可用，已保留当前画面")
            return
        self._index = index
        self.set_image(path)
        title = self._cg_list[index].get("title", "")
        self.ui.set_value("title", f"{index+1:02d} / {len(self._cg_list):02d}    {title}")
        self.ui.set_value("grid", False)
        self.ui.set_value("full", True)
        self.ui.update(0)

    def handle_scroll(self, dy: float, x: float, y: float) -> None:
        if self._index is None:
            grid = self.listing("cards")
            grid.scroll_to(grid.offset - grid.step*dy)
        else:
            super().handle_scroll(dy, x, y)

    def navigate(self, direction: int) -> None:
        if self._index is not None and len(self._available)>1:
            i = self._available.index(self._index)
            self.display(self._available[(i+direction) % len(self._available)])

    def handle_exit(self) -> bool:
        """ESC 或返回按钮 —— 退出画廊或返回网格。"""
        if self._index is None:
            return True
        self._index = None
        self.ui.set_value("full", False)
        self.ui.set_value("image", "")
        self.ui.set_value("grid", True)
        self.ui.update(0)
        return False

    def handle_key(self, symbol: int, shift: bool) -> None:
        if symbol in (key.LEFT, key.RIGHT) and self._index is not None:
            self.navigate(1 if symbol == key.RIGHT else -1)
        elif symbol in (key.PAGEUP, key.PAGEDOWN) and self._index is None:
            grid = self.listing("cards")
            grid.scroll_to(grid.offset + grid.bounds.height*(1 if symbol == key.PAGEDOWN else -1))
        else:
            super().handle_key(symbol, shift)


class CharacterViewer(Gallery):
    """现有素材是完整立绘。只显示一个部件，不叠加。"""

    def __init__(self, batch: Batch, ui_group: Group, width: int, height: int,
                 resource_manager: ResourceManager, config_path: str):
        super().__init__(batch, ui_group, width, height, resource_manager, config_path)
        self.portraits: dict[tuple[str, str], str] = {}
        self._characters: dict[str, dict[str, object]] = {}
        self._variants: dict[str, list[tuple[str, str]]] = {}
        self._current_char = ""
        self._selected = 0
        self._pending = False
        self.ui.actions.register("character", self._character)
        self.ui.actions.register("variant", self._variant)
        self.ui.actions.register("capture", lambda event: self.request_capture())

    def load_config(self) -> None:
        """加载角色差分配置。"""
        self.portraits.clear()
        self._characters.clear()
        self._variants.clear()
        try:
            chars = self._rm.read_json(self._config_path).get("characters", {})
            if not isinstance(chars, dict):
                raise ValueError("characters 需要字典")
            for identity, info in chars.items():
                if not isinstance(info, dict):
                    continue
                self._characters[identity] = info
                variants: list[tuple[str, str]] = []
                self._variants[identity] = variants
                name = str(info.get("script_name", info.get("name", identity)))
                poses = info.get("portraits", {})
                if isinstance(poses, dict):
                    for pose, path in poses.items():
                        if isinstance(path, str) and path:
                            self.portraits[name, pose] = path
                            variants.append((f"表情    /    {pose}", path))
                parts = info.get("parts", {})
                if isinstance(parts, dict):
                    for part, paths in parts.items():
                        if isinstance(paths, list):
                            for path in paths:
                                if isinstance(path, str) and path:
                                    title = Path(path).stem.removeprefix(str(info.get("name", ""))+"-")
                                    variants.append((f"{part}    /    {title}", path))
        except (ValueError, OSError) as exc:
            logger.warning("角色配置加载失败: %s", exc)

    def show(self) -> None:
        self.select_character(next(iter(self._characters), ""))

    def _character(self, event: UIEvent) -> None:
        i = self.listing("characters").index_of(event.target)
        self.select_character(list(self._characters)[i])

    def select_character(self, identity: str) -> None:
        from .gallery_default import default_characters
        self._current_char = identity
        variants = self._variants.get(identity, [])
        self._selected = next((i for i, (_, path) in enumerate(variants)
                               if self._rm.get_image(path) is not None), -1)
        caption, image = variants[self._selected] if self._selected >= 0 else ("暂无可用立绘", "")
        characters = [dict(label=str(data.get("name", name)), selected=name == identity)
                      for name, data in self._characters.items()]
        rows = [dict(label=title, selected=i == self._selected) for i, (title, _) in enumerate(variants)]
        values = dict(characters=characters, variants=rows, image=image, hint=caption,
                      name=str(self._characters.get(identity, {}).get("name", identity)))
        root = (self.ui.load(self._layout, **values) if self._layout
                else self.ui.build(default_characters(), **values))
        self.ui.show(root, self._canvas)
        self.set_image(image)
        if identity:
            self.listing("characters").reveal(list(self._characters).index(identity))

    def _variant(self, event: UIEvent) -> None:
        self.select_variant(self.listing("variants").index_of(event.target))

    def select_variant(self, index: int) -> None:
        title, path = self._variants[self._current_char][index]
        if self._rm.get_image(path) is None:
            self.ui.set_value("hint", "图片不可用，已保留当前立绘")
            return
        view = self.listing("variants")
        if self._selected >= 0:
            view.update_row(self._selected, selected=False)
        self._selected = index
        view.update_row(index, selected=True)
        view.reveal(index)
        self.set_image(path)
        self.ui.set_value("hint", title)

    def handle_key(self, symbol: int, shift: bool) -> None:
        variants = self._variants.get(self._current_char, [])
        if variants and symbol in (key.LEFT, key.RIGHT):
            self.select_variant((self._selected + (1 if symbol == key.RIGHT else -1)) % len(variants))
        else:
            super().handle_key(symbol, shift)

    def request_capture(self) -> None:
        self._pending = True

    def draw(self) -> None:
        """在当前帧完成绘制后保存截图，避免读取上一帧的缓冲区。"""
        if not self._pending:
            return
        self._pending = False
        filename = datetime.now().strftime("screenshot_%Y%m%d_%H%M%S_%f.png")
        try:
            pyglet.image.get_buffer_manager().get_color_buffer().save(filename)
            self.ui.set_value("hint", "截图已保存至游戏运行目录")
        except Exception:
            logger.exception("截图失败")
            self.ui.set_value("hint", "截图失败")

    def hide(self) -> None:
        self._pending = False
        super().hide()
