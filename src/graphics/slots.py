"""存读档与标题确认框。所有控件遵循逻辑画布坐标。"""
from collections.abc import Callable

import pyglet.shapes
import pyglet.text
from pyglet.graphics import Batch, Group

from systems.save_system import SaveSystem
from .spring import INK, MUTED, SEA, PINK, WHITE, PAPER
from .typography import label


class StoryMenu:
    def __init__(self, batch: Batch, saves: SaveSystem, action: Callable[[str, int], None]) -> None:
        self.batch = batch
        self.saves = saves
        self.action = action
        self.mode = ""
        self.page = 0
        self.confirm: int | None = None
        self.items: list[pyglet.shapes.ShapeBase | pyglet.text.Label] = []
        self.buttons: list[tuple[pyglet.shapes.RoundedRectangle, int]] = []
        self.groups = [Group(order=n) for n in range(20, 24)]

    def close(self) -> None:
        self.mode = ""
        self.confirm = None
        for obj in self.items:
            obj.delete()
        self.items.clear()
        self.buttons.clear()

    def show(self, mode: str, page: int = 0, message: str = "", confirm: int | None = None) -> None:
        self.close()
        self.mode, self.page, self.confirm = mode, page, confirm
        shade = pyglet.shapes.Rectangle(0, 0, 1280, 720, color=INK, batch=self.batch, group=self.groups[0])
        shade.opacity = 152
        self.items.append(shade)
        self.items.append(pyglet.shapes.RoundedRectangle(
            165, 89, 950, 542, 30, color=PAPER, batch=self.batch, group=self.groups[1]))
        title = {"save": "保存进度   /   SAVE", "load": "读取进度   /   LOAD",
                 "title": "返回标题   /   TITLE"}[mode]
        self.text(title, 214, 575, 20, PINK)
        self.button(958, 554, 113, 42, -1, "返回")
        if mode == "title" or confirm is not None:
            question = "返回标题？未保存的进度将丢失。" if mode == "title" else (
                f"覆盖第 {confirm or 100:02d} 号存档？" if mode == "save" else "读取存档？未保存的进度将丢失。")
            self.text(question, 640, 402, 19, INK, True)
            self.button(421, 265, 195, 53, -1, "取消")
            self.button(664, 265, 195, 53, -2, "确定")
            return
        for i in range(min(6, 100 - page * 6)):
            # 存档后端编号为 0～99，界面第 100 格对应槽位 0。
            slot = (page * 6 + i + 1) % 100
            data = self.saves.load(slot)
            x, y = 209 + 441*(i % 2), 410 - (i//2)*118
            self.button(x, y, 420, 100, slot, "")
            when = data.timestamp[:16].replace("T", "  ") if data else "空白存档"
            self.text(f"{slot or 100:02d}     {when}", x+22, y+69, 13, SEA)
            preview = str(data.extra_data.get("preview", data.label_name)) if data else "—"
            self.text(preview[:19]+("…" if len(preview)>19 else ""), x+22, y+32, 13, INK)
        self.button(210, 111, 102, 40, -3, "上一页")
        self.button(968, 111, 102, 40, -4, "下一页")
        self.text(message or f"{page+1}   /   17", 640, 132, 13, MUTED, True)

    def text(self, value: str, x: int, y: int, size: int, color: tuple[int, int, int],
             center: bool = False) -> None:
        self.items.append(label(value, x=x, y=y, font_name="Microsoft YaHei", font_size=size,
                                anchor_y="center", anchor_x="center" if center else "left",
                                color=(*color, 255), batch=self.batch, group=self.groups[3]))

    def button(self, x: int, y: int, w: int, h: int, slot: int, caption: str) -> None:
        rect = pyglet.shapes.RoundedRectangle(x, y, w, h, 16, color=SEA if slot < 0 else (231, 243, 247),
                                              batch=self.batch, group=self.groups[2])
        self.items.append(rect)
        self.buttons.append((rect, slot))
        if caption:
            self.text(caption, x+w//2, y+h//2, 13, WHITE, True)

    def click(self, x: int, y: int, in_game: bool) -> None:
        for rect, slot in self.buttons:
            if not (rect.x <= x <= rect.x+rect.width and rect.y <= y <= rect.y+rect.height):
                continue
            if slot == -1:
                if self.confirm is None:
                    self.close()
                else:
                    self.show(self.mode, self.page)
            elif slot == -2:
                self.action(self.mode, self.confirm or 0)
            elif slot in (-3, -4):
                self.show(self.mode, (self.page + (1 if slot == -4 else -1)) % 17)
            elif self.mode == "load" and self.saves.load(slot) is None:
                self.show(self.mode, self.page, "这个位置没有可读取的存档")
            elif (self.mode == "save" and slot in self.saves.list_slots()) or (self.mode == "load" and in_game):
                self.show(self.mode, self.page, confirm=slot)
            else:
                self.action(self.mode, slot)
            return
