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
        self.confirmations: dict[str, bool] = {}
        self.mode = ""
        self.page = 0
        self.focus = -1
        self.confirm: int | None = None
        self.deleting = False
        self._revision: tuple[int, int, int] | None = None
        self.delete_buttons: list[tuple[pyglet.shapes.RoundedRectangle, int]] = []
        self.items: list[pyglet.shapes.ShapeBase | pyglet.text.Label] = []
        self.buttons: list[tuple[pyglet.shapes.RoundedRectangle, int]] = []
        self.groups = [Group(order=n) for n in range(20, 25)]

    def close(self) -> None:
        self.mode = ""
        self.confirm = None
        self.deleting = False
        self._revision = None
        self.delete_buttons.clear()
        for obj in self.items:
            obj.delete()
        self.items.clear()
        self.buttons.clear()
        self.focus = -1

    def back(self) -> None:
        """确认框回到原页，列表回到打开它的页面。"""
        if self.confirm is not None:
            self.show(self.mode, self.page)
        else:
            self.close()

    def show(self, mode: str, page: int = 0, message: str = "",
             confirm: int | None = None, *, deleting: bool = False) -> None:
        self.close()
        self.mode, self.page, self.confirm = mode, page, confirm
        shade = pyglet.shapes.Rectangle(0, 0, 1280, 720, color=INK, batch=self.batch, group=self.groups[0])
        shade.opacity = 152
        self.items.append(shade)
        self.items.append(pyglet.shapes.RoundedRectangle(
            165, 89, 950, 542, 30, color=PAPER, batch=self.batch, group=self.groups[1]))
        self.deleting = deleting
        title = {"about": "关于   /   ABOUT", "reset": "恢复默认   /   RESET",
                 "quick_save": "快速保存   /   QUICK SAVE", "quick_load": "快速读取   /   QUICK LOAD",
                 "save": "保存进度   /   SAVE", "load": "读取进度   /   LOAD",
                 "title": "返回标题   /   TITLE", "quit": "退出游戏   /   EXIT"}[mode]
        if deleting:
            title = "删除存档   /   DELETE"
        self.text(title, 214, 575, 20, PINK)
        if mode == "about":
            self.text(message, 640, 397, 18, INK, True)
            self.button(543, 265, 195, 53, -1, "关闭")
            return
        if mode in ("title", "quit", "reset", "quick_save", "quick_load") or confirm is not None:
            self._confirmation()
            return
        occupied = set(self.saves.list_slots())
        for i in range(min(6, 100 - page * 6)):
            # 存档后端编号为 0～99，界面第 100 格对应槽位 0。
            slot = (page * 6 + i + 1) % 100
            data = self.saves.load(slot) if slot in occupied else None
            x, y = 209 + 441*(i % 2), 410 - (i//2)*118
            self.button(x, y, 420, 100, slot, "")
            when = "空白存档"
            if slot in occupied:
                when = data.timestamp[:16].replace("T", "  ") if data else "无法读取"
                delete = pyglet.shapes.RoundedRectangle(
                    x=x+333, y=y+52, width=70, height=34, radius=15,
                    color=(255, 227, 235), batch=self.batch, group=self.groups[3])
                self.items.append(delete)
                self.delete_buttons.append((delete, slot))
                self.text("删除", x+368, y+69, 12, (167, 38, 78), True)
            self.text(f"{slot or 100:02d}     {when}", x+22, y+69, 13, SEA)
            preview = str(data.extra_data.get("preview", data.label_name)) if data else "—"
            self.text(preview[:19]+("…" if len(preview)>19 else ""), x+22, y+32, 13, INK)
        self.button(210, 111, 102, 40, -3, "上一页")
        self.button(968, 111, 102, 40, -4, "下一页")
        self.text(message or f"{page+1}   /   17", 640, 132, 13, MUTED, True)

    def _confirmation(self) -> None:
        caption = "确定"
        if self.deleting and self.confirm is not None:
            slot = self.confirm
            self._revision = self.saves.revision(slot)
            data = self.saves.load(slot)
            question = f"永久删除第 {slot or 100:02d} 号存档？"
            caption = "确认删除"
            info = "此存档无法读取"
            if data:
                preview = str(data.extra_data.get("preview", data.label_name))
                info = data.timestamp[:16].replace("T", " ") + "    " + preview[:25]
            self.text(info, 640, 393, 13, MUTED, True)
            self.text("存档和对应缩略图将被删除，无法撤销。", 640, 351, 13, PINK, True)
        elif self.mode == "reset":
            question = "恢复所有设置的默认值？存档与鉴赏记录会保留。"
        elif self.mode == "quick_save":
            question = "保存当前进度？已有快速存档将被覆盖。"
        elif self.mode == "quick_load":
            question = "读取快速存档？未保存的进度将丢失。"
        elif self.mode == "title":
            question = "返回标题？未保存的进度将丢失。"
        elif self.mode == "quit":
            question = "确定要退出游戏吗？未保存的进度将丢失。"
        elif self.mode == "save":
            question = f"覆盖第 {self.confirm or 100:02d} 号存档？"
        else:
            question = "读取存档？未保存的进度将丢失。"
        self.text(question, 640, 457 if self.deleting else 402, 19, INK, True)
        self.button(421, 265, 195, 53, -1, "取消")
        self.button(664, 265, 195, 53, -2, caption)

    def _delete(self, slot: int) -> None:
        if self._revision is None or self._revision != self.saves.revision(slot):
            message = "存档已变更或不可用，请重新选择"
        elif not self.saves.delete(slot):
            message = "删除失败，请检查文件权限或占用情况"
        elif self.saves.get_thumbnail_path(slot).exists():
            message = "已删除进度，缩略图清理失败"
        else:
            message = f"已删除第 {slot or 100:02d} 号存档"
        self.show(self.mode, self.page, message)

    def text(self, value: str, x: int, y: int, size: int, color: tuple[int, int, int],
             center: bool = False) -> None:
        self.items.append(label(value, x=x, y=y, font_name="Microsoft YaHei", font_size=size,
                                anchor_y="center", anchor_x="center" if center else "left",
                                color=(*color, 255), batch=self.batch, group=self.groups[4]))

    def _button_color(self, slot: int) -> tuple[int, int, int]:
        if self.deleting and slot == -2:
            return (196, 48, 92)
        return SEA if slot < 0 else (231, 243, 247)

    def button(self, x: int, y: int, w: int, h: int, slot: int, caption: str) -> None:
        color = self._button_color(slot)
        rect = pyglet.shapes.RoundedRectangle(x=x, y=y, width=w, height=h, radius=16, color=color,
                                              batch=self.batch, group=self.groups[2])
        self.items.append(rect)
        self.buttons.append((rect, slot))
        if caption:
            self.text(caption, x+w//2, y+h//2, 13, WHITE, True)

    def navigate(self, direction: int, in_game: bool) -> None:
        """按键移动到可见按钮，确认默认落在取消，删除只允许显式点击发起。"""
        if not self.buttons:
            return
        if direction == 0:
            if self.focus < 0:
                if self.buttons[0][1] != -1:
                    return
                self.focus = 0
            rect, _ = self.buttons[self.focus]
            self.click(int(rect.x + rect.width / 2), int(rect.y + rect.height / 2), in_game)
            return
        if self.focus >= 0:
            rect, slot = self.buttons[self.focus]
            rect.color = self._button_color(slot)
        if self.focus < 0:
            self.focus = 0 if direction > 0 else len(self.buttons) - 1
        else:
            self.focus = (self.focus + direction) % len(self.buttons)
        rect, slot = self.buttons[self.focus]
        rect.color = PINK if slot < 0 else (255, 210, 225)

    def click(self, x: int, y: int, in_game: bool) -> None:
        # 删除按钮位于存档卡片内部，必须先消费点击。
        for rect, slot in self.delete_buttons:
            if rect.x <= x <= rect.x + rect.width and rect.y <= y <= rect.y + rect.height:
                self.show(self.mode, self.page, confirm=slot, deleting=True)
                return
        for rect, slot in self.buttons:
            if not (rect.x <= x <= rect.x+rect.width and rect.y <= y <= rect.y+rect.height):
                continue
            if slot == -1:
                self.back()
            elif slot == -2:
                if self.deleting and self.confirm is not None:
                    self._delete(self.confirm)
                else:
                    self.action(self.mode, self.confirm or 0)
            elif slot in (-3, -4):
                self.show(self.mode, (self.page + (1 if slot == -4 else -1)) % 17)
            elif self.mode == "load" and self.saves.load(slot) is None:
                self.show(self.mode, self.page, "这个位置没有可读取的存档")
            elif self.confirmations.get(self.mode, True) and (
                (self.mode == "save" and slot in self.saves.list_slots()) or (self.mode == "load" and in_game)
            ):
                self.show(self.mode, self.page, confirm=slot)
            else:
                self.action(self.mode, slot)
            return
