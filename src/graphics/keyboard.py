"""键盘图只生成绘制指令。键帽与标注共用快捷键表和悬停逻辑。"""
from __future__ import annotations

from collections.abc import Iterable
from core.shortcuts import FUNCTIONS, HELP
from ui import Component, Ellipse, Fill, Line, Primitive, Rect, Text, UIEvent
from ui.render import RGB
from .spring import WHITE, INK, SEA, PINK

MINT = (200, 240, 237)
LINE = (69, 161, 170)


class KeyboardDiagram(Component):
    tracks_pointer = True

    def __init__(self) -> None:
        super().__init__()
        self.items: list[Primitive] = []
        self.hits: list[tuple[Rect, str]] = []
        self.keys: dict[str, Rect] = {}
        self.active = ""

    def on_layout(self) -> None:
        self._build()

    def _build(self) -> None:
        self.items.clear()
        self.keys.clear()
        self.hits.clear()
        self._rect(245, 166, 790, 268, 15, (98, 172, 179))
        self._rect(247, 171, 786, 261, 13, (231, 247, 245))
        self.key("Esc", 261, 383)
        for i in range(12):
            self.key(f"F{i+1}", 327 + 44*i + 23*(i//4), 383)
        rows: list[list[tuple[str, float]]] = [
            [("·",1), *[(str(n%10),1) for n in range(1,11)], ("-",1), ("=",1), ("Back",2)],
            [("Tab",1.5), *[(n,1) for n in "QWERTYUIOP[]"], ("／",1.5)],
            [("Caps",1.8), *[(n,1) for n in "ASDFGHJKL；’"], ("Enter",2.2)],
            [("Shift",2.2), *[(n,1) for n in "ZXCVBNM，。？"], ("Shift",2.8)],
            [("Ctrl",1.5), ("",1.2), ("Alt",1.4), ("Space",6.5), ("Alt",1.4),
             ("",1.5), ("Ctrl",1.5)],
        ]
        for row, specs in enumerate(rows):
            x = 261.0
            for name, units in specs:
                self.key(name, round(x), 338-row*39, round(units*43)-4)
                x += units*43
        for i, names in enumerate([("Ins","Home","PgUp"), ("Del","End","PgDn"),
                                   (None,"↑",None), ("←","↓","→")]):
            for j, symbol in enumerate(names):
                if symbol:
                    self.key(symbol, 913+37*j, 338-(i if i < 2 else i+1)*39, 34)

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

    def _point(self, x: float, y: float) -> tuple[float, float]:
        # 键盘内部保留原图的设计坐标，命中区域也使用同一变换。
        b = self.bounds
        return b.x + x*b.width/1280, b.y + (538-y)*b.height/440

    def _rect(self, x: float, y: float, w: float, h: float, radius: float, rgb: RGB) -> Rect:
        rect = Rect(*self._point(x, y+h), w*self.bounds.width/1280, h*self.bounds.height/440)
        self.items.append(Fill(rect, rgb, radius))
        return rect

    def text(self, value: str, x: float, y: float, size: float, rgb: RGB) -> None:
        self.items.append(Text(value, *self._point(x, y), rgb, size, bold=True))

    def key(self, name: str, x: float, y: float, width: float = 39) -> None:
        bound = name in HELP
        self._rect(x, y-2, width, 34, 5, LINE if bound else (190, 218, 218))
        fill = (255, 188, 211) if bound and self.active == name else MINT if bound else WHITE
        rect = self._rect(x, y, width, 34, 5, fill)
        self.text(name, x+width/2, y+17, 9 if width < 40 and len(name)>3 else 11,
                  INK if bound else (148, 172, 194))
        if bound:
            self.hits.append((rect, name))
            self.keys.setdefault(name, rect)

    def tag(self, name: str, title: str, x: float, y: float, width: int, side: str) -> None:
        key = self.keys[name]
        kx, ky = key.x+key.width/2, key.y+key.height/2
        target = self._point(x, y)
        if side in ("top", "bottom"):
            ky = key.y if side == "top" else key.y + key.height
            elbow = (kx, (target[1]+ky)/2)
        else:
            kx = key.x if side == "left" else key.x + key.width
            elbow = (self._point(222 if side == "left" else 1055, y)[0], ky)
        self.items.append(Line((kx,ky), elbow, LINE, 1.5))
        self.items.append(Line(elbow, target, LINE, 1.5))
        self.items.append(Ellipse(kx, ky, 3.5, 3.5, SEA))
        rect = self._rect(x-width/2, y-15, width, 30, 15, PINK if self.active == name else SEA)
        self.text(title, x, y, 12, WHITE)
        self.hits.append((rect, name))

    def handle_event(self, event: UIEvent) -> bool:
        if event.kind in ("move", "leave"):
            name = ""
            if event.kind == "move" and event.x is not None and event.y is not None:
                x, y = event.x, event.y
                name = next((key for rect, key in self.hits if rect.contains(x, y)), "")
            if self.active != name:
                self.active = name
                self._build()
                self.dirty = True
                self.handle_event(UIEvent("help", self, value=HELP.get(name, "")))
            return True
        return super().handle_event(event)

    def draw(self) -> Iterable[Primitive]:
        return self.items
