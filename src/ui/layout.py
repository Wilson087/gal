"""左上角原点，坐标均为逻辑像素。布局策略只计算矩形，不写组件状态。"""
from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from math import ceil, isfinite


@dataclass(frozen=True, slots=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    def intersect(self, other: "Rect") -> "Rect":
        x, y = max(self.x, other.x), max(self.y, other.y)
        right = min(self.x+self.width, other.x+other.width)
        bottom = min(self.y+self.height, other.y+other.height)
        return Rect(x, y, max(0, right-x), max(0, bottom-y))

    def contains(self, x: float, y: float) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


def pixels(value: float | str, total: float) -> float:
    if isinstance(value, str) and value.endswith("%"):
        value = float(value[:-1]) * total / 100
    if isinstance(value, (bool, str)) or not isfinite(value):
        raise ValueError(f"尺寸应为数字或百分比，收到 {value!r}")
    return value


@dataclass(frozen=True, slots=True)
class Box:
    x: float | str = 0
    y: float | str = 0
    width: float | str = "100%"
    height: float | str = "100%"

    @classmethod
    def take(cls, style: dict[str, object]) -> "Box":
        def length(key: str, default: float | str) -> float | str:
            value = style.pop(key, default)
            if isinstance(value, bool) or not isinstance(value, (int, float, str)):
                raise ValueError(f"{key} 必须为数字或百分比")
            pixels(value, 100)
            return value

        return cls(length("x", 0), length("y", 0),
                   length("width", "100%"), length("height", "100%"))

    def resolve(self, parent: Rect) -> Rect:
        return Rect(parent.x + pixels(self.x, parent.width),
                    parent.y + pixels(self.y, parent.height),
                    pixels(self.width, parent.width), pixels(self.height, parent.height))


class Layout(ABC):
    @abstractmethod
    def calculate(self, bounds: Rect, children: Sequence[Box]) -> list[Rect]:
        """按子组件顺序返回绝对坐标，每个可见子项对应一个矩形。"""


class Absolute(Layout):
    def calculate(self, bounds: Rect, children: Sequence[Box]) -> list[Rect]:
        return [child.resolve(bounds) for child in children]


class Stack(Layout):
    def calculate(self, bounds: Rect, children: Sequence[Box]) -> list[Rect]:
        return [bounds] * len(children)


class Linear(Layout):
    horizontal = False

    def __init__(self, gap: float = 0, center: bool = False):
        self.gap = pixels(gap, 0)
        self.center = center

    def calculate(self, bounds: Rect, children: Sequence[Box]) -> list[Rect]:
        result = []
        x, y = bounds.x, bounds.y
        sizes = [child.resolve(bounds) for child in children]
        if self.center and sizes:
            spacing = (len(sizes) - 1) * self.gap
            if self.horizontal:
                x += (bounds.width - sum(s.width for s in sizes) - spacing) / 2
            else:
                y += (bounds.height - sum(s.height for s in sizes) - spacing) / 2
        for size in sizes:
            result.append(Rect(x, y, size.width, size.height))
            if self.horizontal:
                x += size.width + self.gap
            else:
                y += size.height + self.gap
        return result


class Vertical(Linear):
    pass


class Horizontal(Linear):
    horizontal = True


class Grid(Layout):
    def __init__(self, columns: int, gap: float = 0):
        if type(columns) is not int or columns < 1:
            raise ValueError("columns 必须为正整数")
        self.columns = columns
        self.gap = pixels(gap, 0)

    def calculate(self, bounds: Rect, children: Sequence[Box]) -> list[Rect]:
        rows = max(1, ceil(len(children) / self.columns))
        dx = (bounds.width + self.gap) / self.columns
        dy = (bounds.height + self.gap) / rows
        return [Rect(bounds.x + i % self.columns * dx, bounds.y + i // self.columns * dy,
                     dx - self.gap, dy - self.gap) for i in range(len(children))]


class AspectRatio(Layout):
    """在父区域中居中放入指定比例的内容。"""

    def __init__(self, ratio: float = 16/9):
        if not isfinite(ratio) or ratio <= 0:
            raise ValueError("宽高比必须为正数")
        self.ratio = ratio

    def calculate(self, bounds: Rect, children: Sequence[Box]) -> list[Rect]:
        w = min(bounds.width, bounds.height*self.ratio)
        h = w/self.ratio
        return [Rect(bounds.x+(bounds.width-w)/2, bounds.y+(bounds.height-h)/2, w, h)] * len(children)
