"""存读档列表和模态确认框。槽位与存档操作由适配层管理。"""
from __future__ import annotations

from collections.abc import Callable, Iterator
from math import ceil
from typing import TYPE_CHECKING

from pyglet.graphics import Batch, Group

from config import MAX_SAVE_SLOTS
from systems.save_system import SaveSystem
from ui import Button, Component, Container, Rect, UIEvent, UIRuntime
from .ui_renderer import PygletRenderer

if TYPE_CHECKING:
    from systems.resource import ResourceManager
    from core.state import SaveData

TITLES = {
    "rewind": "回到选择   /   REPLAY",
    "rewind_error": "无法重选   /   REPLAY",
    "about": "关于   /   ABOUT", "reset": "恢复默认   /   RESET",
    "quick_save": "快速保存   /   QUICK SAVE", "quick_load": "快速读取   /   QUICK LOAD",
    "save": "保存进度   /   SAVE", "load": "读取进度   /   LOAD",
    "title": "返回标题   /   TITLE", "quit": "退出游戏   /   EXIT",
    "delete": "删除存档   /   DELETE",
}
QUESTIONS = {
    "reset": "恢复所有设置的默认值？存档与鉴赏记录会保留。",
    "quick_save": "保存当前进度？已有快速存档将被覆盖。",
    "quick_load": "读取快速存档？未保存的进度将丢失。",
    "title": "返回标题？未保存的进度将丢失。",
    "quit": "确定要退出游戏吗？未保存的进度将丢失。",
    "load": "读取存档？未保存的进度将丢失。",
}


class SlotGrid(Container):
    """card 是独立的组件文档，按本页实际槽位逐个实例化。"""

    def __init__(self, card: dict[str, object], capacity: int = 6):
        super().__init__()
        if type(capacity) is not int or not 1 <= capacity <= MAX_SAVE_SLOTS:
            raise ValueError("存档页容量超出范围")
        if not isinstance(card, dict):
            raise ValueError("card 需要组件文档")
        self.card = card
        self.capacity = capacity


class Slot(Container):
    def __init__(self, number: int):
        super().__init__()
        self.number = number


class DeleteButton(Button):
    # 删除按钮位于存档卡片内部，必须先消费点击。
    focusable = False


def _grids(node: Component) -> Iterator[SlotGrid]:
    if isinstance(node, SlotGrid):
        yield node
    elif isinstance(node, Container):
        for child in node.children:
            yield from _grids(child)


def _number(event: UIEvent) -> int:
    item: Component | None = event.target
    while item is not None:
        if isinstance(item, Slot):
            return item.number
        item = item.parent
    raise ValueError("存档操作必须位于槽位卡片内")


def _excerpt(value: object, limit: int) -> str:
    line = " ".join(str(value).splitlines())
    return line[:limit] + "…" if len(line) > limit else line


class StoryMenu:
    def __init__(self, batch: Batch, saves: SaveSystem, action: Callable[[str, int], None],
                 width: int = 1280, height: int = 720) -> None:
        self.saves = saves
        self.action = action
        self.confirmations: dict[str, bool] = {}
        self.mode = ""
        self.page = 0
        self._pages = 1
        self._titles: dict[str, object] = {}
        self._in_game = False
        self._keyboard = False
        self.confirm: int | None = None
        self.deleting = False
        self._revision: tuple[int, int, int] | None = None
        self._canvas = Rect(0, 0, width, height)
        self._slots_layout: str | None = None
        self._confirm_layout: str | None = None
        self._renderer = PygletRenderer(batch, Group(order=20), height, None)
        self.ui = UIRuntime(self._renderer)
        self.ui.components.register("SlotGrid", SlotGrid)
        self.ui.components.register("DeleteButton", DeleteButton)
        actions = self.ui.actions
        actions.register("back", lambda event: self.back())
        actions.register("accept", self._accept)
        actions.register("previous", lambda event: self.show(self.mode, (self.page-1) % self._pages))
        actions.register("next", lambda event: self.show(self.mode, (self.page+1) % self._pages))
        actions.register("choose", self._choose)
        actions.register("delete", self._request_delete)

    def configure(self, resources: ResourceManager, slots: str | None, confirm: str | None,
                  register: Callable[[UIRuntime], None] | None) -> None:
        self.ui.resources = self._renderer.resources = resources
        try:
            self._titles = resources.read_json("data/choices.json")
        except (ValueError, OSError):
            self._titles = {}
        self._slots_layout, self._confirm_layout = slots, confirm
        if (slots or confirm) and register:
            register(self.ui)

    def close(self) -> None:
        self.ui.hide()
        self.mode = ""
        self.confirm = None
        self.deleting = False
        self._revision = None
        self._keyboard = False

    def back(self) -> None:
        """确认框回到原页，列表回到打开它的页面。"""
        if self.confirm is not None:
            self.show(self.mode, self.page)
        else:
            self.close()

    def show(self, mode: str, page: int = 0, message: str = "",
             confirm: int | None = None, *, deleting: bool = False) -> None:
        listing = mode in ("save", "load") and confirm is None
        self.mode, self.page, self.confirm = mode, page, confirm
        self.deleting = deleting
        self._keyboard = False
        self._revision = self.saves.revision(confirm) if confirm is not None else None
        root = self._list(message) if listing else self._confirmation(message)
        self.ui.show(root, self._canvas)
        if listing:
            self.ui.set_value("page", f"{self.page+1}   /   {self._pages}")
            self.ui.update(0)

    def summary(self, data: SaveData) -> tuple[str, str]:
        meta = data.extra_data
        node = meta.get("identity")
        preview = str(meta.get("preview", data.label_name))
        if not (isinstance(node, dict) and node.get("kind") == "choice") and preview != "分支选择":
            return preview, ""
        cid = str(node.get("choice_id", "")) if isinstance(node, dict) else ""
        previous = data.dialogue_history[-1].get("text", "") if data.dialogue_history else ""
        title = self._titles.get(cid) if cid else None
        short = title if isinstance(title, str) and title else previous or "分支选择"
        return " · ".join(filter(None, (data.background_id, short))), previous

    def _list(self, message: str) -> Component:
        from .slots_default import default_slots
        values = dict(title=TITLES[self.mode], page="", message=message)
        root = (self.ui.load(self._slots_layout, **values) if self._slots_layout
                else self.ui.build(default_slots(), **values))
        grids = list(_grids(root))
        if len(grids) != 1 or grids[0].children:
            raise ValueError("存档布局需要一个空的 SlotGrid")
        grid = grids[0]
        self._pages = ceil(MAX_SAVE_SLOTS / grid.capacity)
        self.page %= self._pages
        occupied = set(self.saves.list_slots())
        for i in range(grid.capacity):
            number = self.page * grid.capacity + i + 1
            if number > MAX_SAVE_SLOTS:
                grid.add(Container())  # 尾页留空，网格尺寸不随存档数量变化。
                continue
            # 存档后端编号为 0～99，界面第 100 格对应槽位 0。
            slot = number % MAX_SAVE_SLOTS
            data = self.saves.load(slot) if slot in occupied else None
            when = "无法读取" if slot in occupied else "空白存档"
            preview = "—"
            if data:
                when = data.timestamp[:16].replace("T", "  ")
                preview = _excerpt(self.summary(data)[0], 19)
            cell = Slot(slot)
            cell.add(self.ui.build(grid.card, number=f"{number:02d}", time=when,
                                   preview=preview, occupied=slot in occupied))
            grid.add(cell)
        return root

    def preview_rewind(self, row: int, data: SaveData) -> None:
        summary, previous = self.summary(data)
        self.close()
        self.mode = "rewind"
        self._rewind_row = row
        root = self._confirmation(_excerpt(summary, 22), _excerpt(previous, 36))
        self.ui.show(root, self._canvas)

    def _confirmation(self, message: str, context: str = "") -> Component:
        from .slots_default import default_confirm
        info = warning = ""
        about = self.mode in ("about", "rewind_error")
        if self.mode == "rewind":
            question = "回到「" + message + "」？"
            info = context or "回到该选择出现之前"
            warning = "将舍弃此后的本周目进度，手动档和快速档不受影响。"
        elif self.confirm is not None:
            slot = self.confirm
            data = self.saves.load(slot)
            info = "此存档无法读取"
            if data:
                summary, previous = self.summary(data)
                preview = _excerpt(summary, 23)
                if previous and not self.deleting:
                    warning = _excerpt("上句  " + previous, 36)
                info = data.timestamp[:16].replace("T", " ") + "    " + preview
            if self.deleting:
                question = f"永久删除第 {slot or MAX_SAVE_SLOTS:02d} 号存档？"
                warning = "存档和对应缩略图将被删除，无法撤销。"
            elif self.mode == "save":
                question = f"覆盖第 {slot or MAX_SAVE_SLOTS:02d} 号存档？"
            else:
                question = QUESTIONS["load"]
        else:
            question = message if about else QUESTIONS[self.mode]
        values = dict(title=TITLES["delete" if self.deleting else self.mode],
                      question=question, info=info, warning=warning, about=about,
                      prompt=not about, caption="确认删除" if self.deleting else "确认重选" if self.mode == "rewind" else "确定",
                      deleting=self.deleting, normal=not (self.deleting or about),
                      detailed=bool(info), simple=not info)
        return (self.ui.load(self._confirm_layout, **values) if self._confirm_layout
                else self.ui.build(default_confirm(), **values))

    def _request_delete(self, event: UIEvent) -> None:
        if event.x is not None:
            self.show(self.mode, self.page, confirm=_number(event), deleting=True)

    def _choose(self, event: UIEvent) -> None:
        slot = _number(event)
        if self.mode == "load" and self.saves.load(slot) is None:
            self.show(self.mode, self.page, "这个位置没有可读取的存档")
        elif self.confirmations.get(self.mode, True) and (
            (self.mode == "save" and slot in self.saves.list_slots()) or (self.mode == "load" and self._in_game)
        ):
            self.show(self.mode, self.page, confirm=slot)
        else:
            self.action(self.mode, slot)

    def _accept(self, event: UIEvent) -> None:
        if self.confirm is not None:
            if self._revision is None or self._revision != self.saves.revision(self.confirm):
                self.show(self.mode, self.page, "存档已变更或不可用，请重新选择")
                return
            if self.deleting:
                self._delete(self.confirm)
                return
        elif self.mode in ("about", "rewind_error", "save", "load"):
            return
        self.action(self.mode, self._rewind_row if self.mode == "rewind" else self.confirm or 0)

    def _delete(self, slot: int) -> None:
        if not self.saves.delete(slot):
            message = "删除失败，请检查文件权限或占用情况"
        elif self.saves.get_thumbnail_path(slot).exists():
            message = "已删除进度，缩略图清理失败"
        else:
            message = f"已删除第 {slot or MAX_SAVE_SLOTS:02d} 号存档"
        self.show(self.mode, self.page, message)

    def motion(self, x: int, y: int) -> None:
        self.ui.motion(x, self._canvas.height-y)
        self._keyboard = False

    def navigate(self, direction: int, in_game: bool) -> None:
        """按键移动到可见按钮，确认默认落在取消，删除只允许显式点击发起。"""
        self._in_game = in_game
        if direction:
            if not self._keyboard:
                self.ui.clear_focus()
            self.ui.step(direction, wrap=True)
            self._keyboard = True
        elif self._keyboard:
            self.ui.activate()
        elif self.confirm is not None or self.mode not in ("save", "load"):
            self.back()

    def click(self, x: int, y: int, in_game: bool) -> None:
        self._in_game = in_game
        self.ui.press(x, self._canvas.height-y)
