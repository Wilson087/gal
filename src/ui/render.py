"""绘制指令只描述逻辑坐标与外观。不依赖 pyglet。"""
from dataclasses import dataclass
from typing import Literal, Protocol

from .layout import Rect

type RGB = tuple[int, int, int]


def color(value: str) -> RGB:
    if not isinstance(value, str) or len(value) != 7 or not value.startswith("#"):
        raise ValueError(f"需要 #RRGGBB 颜色，收到 {value!r}")
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:], 16)


@dataclass(frozen=True, slots=True)
class Fill:
    rect: Rect
    color: RGB
    radius: float = 0
    opacity: int = 255


@dataclass(frozen=True, slots=True)
class Text:
    text: str
    x: float
    y: float
    color: RGB
    size: float = 15
    font: str = "Microsoft YaHei"
    align: Literal["left", "center", "right"] = "center"
    bold: bool = False
    opacity: int = 255


@dataclass(frozen=True, slots=True)
class Ellipse:
    x: float
    y: float
    rx: float
    ry: float
    color: RGB
    rotation: float = 0
    opacity: int = 255


@dataclass(frozen=True, slots=True)
class Picture:
    rect: Rect
    paths: tuple[str, ...]
    fit: str = "cover"


type Primitive = Fill | Text | Ellipse | Picture


class Renderer(Protocol):
    def sync(self, order: int, primitives: tuple[Primitive, ...]) -> None: ...
    def clear(self) -> None: ...


class MemoryRenderer:
    """无窗口测试或编辑器检查用。"""

    def __init__(self) -> None:
        self.frames: dict[int, tuple[Primitive, ...]] = {}

    def sync(self, order: int, primitives: tuple[Primitive, ...]) -> None:
        self.frames[order] = primitives

    def clear(self) -> None:
        self.frames.clear()
