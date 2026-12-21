"""快捷键帮助页。按键与标注均接受鼠标指向。"""
from __future__ import annotations

import pyglet.shapes as shapes
from pyglet.graphics import Batch, Group
from pyglet.text import Label
from core.shortcuts import FUNCTIONS, HELP
from .typography import label
from .spring import WHITE, INK, SEA, PINK

MINT = (200, 240, 237)
LINE = (69, 161, 170)


class KeyboardDiagram:
    def __init__(self, batch: Batch, parent: Group) -> None:
        self.items: list[shapes.ShapeBase | Label] = []
        self.hits: list[tuple[float, float, float, float, str]] = []
        self.keys: dict[str, list[shapes.RoundedRectangle]] = {}
        self.tags: dict[str, shapes.RoundedRectangle] = {}
        self.active = ""
        self.centers: dict[str, tuple[float, float]] = {}
        self.batch = batch
        self.groups = [Group(order=i, parent=parent) for i in range(7)]
        self.box(245, 166, 790, 268, 15, (98, 172, 179), 0)
        self.box(247, 171, 786, 261, 13, (231, 247, 245), 1)
        self.key("Esc", 261, 383)
        for i in range(12):
            self.key(f"F{i+1}", 327 + 44*i + 23*(i//4), 383)
        rows = [
            [("·",1), *[(str(n%10),1) for n in range(1,11)], ("-",1), ("=",1), ("Back",2)],
            [("Tab",1.5), *[(n,1) for n in "QWERTYUIOP[]"], ("／",1.5)],
            [("Caps",1.8), *[(n,1) for n in "ASDFGHJKL；’"], ("Enter",2.2)],
            [("Shift",2.2), *[(n,1) for n in "ZXCVBNM，。？"], ("Shift",2.8)],
            [("Ctrl",1.5), ("",1.2), ("Alt",1.4), ("Space",6.5), ("Alt",1.4),
             ("",1.5), ("Ctrl",1.5)],
        ]
        for row, specs in enumerate(rows):
            x = 261
            for name, units in specs:
                self.key(name, round(x), 338-row*39, round(units*43)-4)
                x += units*43
        for i, names in enumerate([("Ins","Home","PgUp"), ("Del","End","PgDn"),
                                   (None,"↑",None), ("←","↓","→")]):
            for j, name in enumerate(names):
                if name:
                    self.key(name, 913+37*j, 338-(i if i < 2 else i+1)*39, 34)

        for i, (name, binding) in enumerate(FUNCTIONS.items()):
            self.tag(name, binding.title, 169+i*105, 500, 94, "top")
        for name, title, y in [("Esc","取消 / 返回",400), ("Tab","焦点后移",316),
                               ("Shift","组合键",238), ("Ctrl","按住快进",187)]:
            self.tag(name, title, 126, y, 155, "left")
        for name, title, y in [("PgUp","文本回看",372), ("PgDn","下一页",327),
                               ("Enter","继续 / 确定",282), ("↑","焦点前移",237),
                               ("→","焦点后移",192)]:
            self.tag(name, title, 1154, y, 155, "right")
        self.tag("Space", "继续 / 确定", 574, 128, 150, "bottom")
        self.tag("←", "焦点前移", 823, 128, 132, "bottom")
        self.tag("↓", "焦点后移", 1000, 128, 132, "bottom")

    def box(self, x, y, w, h, r, color, layer):
        rect = shapes.RoundedRectangle(x=x, y=y, width=w, height=h, radius=r, color=color,
                                       batch=self.batch, group=self.groups[layer])
        self.items.append(rect)
        return rect

    def text(self, value, x, y, size, color, layer):
        self.items.append(label(value, x=x, y=y, anchor_x="center", anchor_y="center",
                                 font_name="Microsoft YaHei", font_size=size, weight="bold",
                                 color=(*color, 255), batch=self.batch, group=self.groups[layer]))

    def key(self, name, x, y, width=39):
        bound = name in HELP
        self.box(x, y-2, width, 34, 5, LINE if bound else (190, 218, 218), 2)
        rect = self.box(x, y, width, 34, 5, MINT if bound else WHITE, 3)
        self.text(name, x+width/2, y+17, 9 if width < 40 and len(name)>3 else 11,
                  INK if bound else (148, 172, 194), 4)
        if bound:
            self.hits.append((x, y, width, 34, name))
            self.keys.setdefault(name, []).append(rect)
            self.centers.setdefault(name, (x+width/2, y+17))

    def tag(self, name, title, x, y, width, side):
        kx, ky = self.centers[name]
        if side in ("top", "bottom"):
            ky += 17 if side == "top" else -17
            middle = (y+ky)/2
            points = [(kx, ky), (kx, middle), (x, y)]
        else:
            rect = self.keys[name][0]
            kx = rect.x if side == "left" else rect.x + rect.width
            points = [(kx, ky), (222 if side=="left" else 1055, ky), (x, y)]
        for a, b in zip(points, points[1:]):
            self.items.append(shapes.Line(*a, *b, thickness=1.5, color=LINE,
                                          batch=self.batch, group=self.groups[5]))
        self.items.append(shapes.Circle(kx, ky, 3.5, color=SEA, batch=self.batch, group=self.groups[5]))
        self.tags[name] = self.box(x-width/2, y-15, width, 30, 15, SEA, 6)
        self.text(title, x, y, 12, WHITE, 6)
        self.hits.append((x-width/2, y-15, width, 30, name))

    def point(self, x: float, y: float) -> str:
        name = next((n for a,b,w,h,n in self.hits if a<=x<=a+w and b<=y<=b+h), "")
        if self.active != name:
            for rect in self.keys.get(self.active, ()):
                rect.color = MINT
            for rect in self.keys.get(name, ()):
                rect.color = (255, 188, 211)
            if self.active in self.tags:
                self.tags[self.active].color = SEA
            if name in self.tags:
                self.tags[name].color = PINK
            self.active = name
        return HELP.get(name, "")

    def delete(self) -> None:
        for item in self.items:
            item.delete()
        self.items.clear()
        self.keys.clear()
        self.tags.clear()
        self.hits.clear()
