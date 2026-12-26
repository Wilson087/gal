"""标准组件、项目自定义组件共用的生命周期与事件。"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Literal

from .layout import Absolute, Box, Layout, Rect
from .render import Fill, Picture, Primitive, Text, color


@dataclass(frozen=True, slots=True)
class UIEvent:
    kind: str
    target: Component
    x: float | None = None
    y: float | None = None
    value: object = None


class Component:
    focusable = False
    draggable = False
    tracks_pointer = False

    def __init__(self) -> None:
        self.id = ""
        self.parent: Container | None = None
        self.box = Box()
        self.bounds = Rect(0, 0, 0, 0)
        self.clip: Rect | None = None
        self.visible = True
        self.enabled = True
        self.focused = False
        self.dirty = True
        self.bindings: dict[str, str] = {}
        self.events: dict[str, Callable[[UIEvent], None]] = {}

    @classmethod
    def from_dict(cls, props: Mapping[str, object]) -> Component:
        return cls(**props)

    def on_mount(self) -> None:
        pass

    def on_unmount(self) -> None:
        pass

    def on_binding(self, prop: str, value: object) -> None:
        """可选的运行时属性更新，构造时已将初值传入 from_dict。"""

    def apply_binding(self, prop: str, value: object) -> bool:
        """更新绑定，返回是否需要重新布局。"""
        self.dirty = True
        if prop in ("visible", "enabled"):
            if not isinstance(value, bool):
                raise ValueError(f"{prop} 必须为布尔值")
            changed = getattr(self, prop) != value
            setattr(self, prop, value)
            return changed
        self.on_binding(prop, value)
        return False

    def on_layout(self) -> None:
        pass

    def update(self, dt: float) -> None:
        pass

    def draw(self) -> Iterable[Primitive]:
        return ()

    def hit_test(self, x: float, y: float) -> bool:
        return self.bounds.contains(x, y)

    def handle_event(self, event: UIEvent) -> bool:
        handler = self.events.get(event.kind)
        if handler is None:
            return False
        handler(event)
        return True


class Container(Component):
    layout_pending = False

    def child_clip(self, child: Component) -> Rect | None:
        if self.clip_children:
            return self.bounds if self.clip is None else self.clip.intersect(self.bounds)
        return self.clip

    def arrange(self) -> list[tuple[Component, Rect]]:
        children = [c for c in self.children if c.visible]
        regions = self.layout.calculate(self.bounds, [c.box for c in children])
        return list(zip(children, regions, strict=True))

    def __init__(self, *, layout: Layout | None = None, keep_focus: bool = False, clip_children: bool = False) -> None:
        super().__init__()
        self.layout = layout or Absolute()
        self.keep_focus = keep_focus
        self.clip_children = clip_children
        self.children: list[Component] = []

    def populate(self, build: Callable[[Mapping[str, object], Mapping[str, object]], Component]) -> None:
        """声明的子节点构建完毕后，容器可在挂载前追加动态子树。"""

    def add(self, child: Component) -> None:
        parent: Component | None = self
        while parent is not None:
            if parent is child:
                raise ValueError("不能循环嵌套组件")
            parent = parent.parent
        if child.parent is not None:
            raise ValueError("组件已有父容器")
        child.parent = self
        self.children.append(child)


class Repeater(Container):
    """按数据行构建模板子树，布局与其他容器相同。"""

    def __init__(self, items: list[dict[str, object]], template: dict[str, object]):
        super().__init__()
        if not isinstance(items, list) or not isinstance(template, dict):
            raise ValueError("Repeater 需要 items 列表和 template 组件文档")
        self.items, self.template = items, template

    def populate(self, build: Callable[[Mapping[str, object], Mapping[str, object]], Component]) -> None:
        if self.children:
            raise ValueError("Repeater 只能通过 template 生成子项")
        for row in self.items:
            self.add(build(self.template, row))

    @staticmethod
    def index_of(target: Component) -> int:
        while target.parent is not None:
            if isinstance(target.parent, Repeater):
                return target.parent.children.index(target)
            target = target.parent
        raise ValueError("组件不在 Repeater 内")


class Panel(Container):
    def __init__(self, background: str = "#FFFFFF", radius: float = 0, opacity: int = 255):
        super().__init__()
        self.background = color(background)
        self.radius = radius
        if type(opacity) is not int or not 0 <= opacity <= 255:
            raise ValueError("opacity 必须为 0 到 255 的整数")
        self.opacity = opacity

    def on_binding(self, prop: str, value: object) -> None:
        if prop == "opacity":
            if type(value) is not int or not 0 <= value <= 255:
                raise ValueError("opacity 必须为 0 到 255 的整数")
            self.opacity = value

    def draw(self) -> Iterable[Primitive]:
        yield Fill(self.bounds, self.background, self.radius, self.opacity)


class Label(Component):
    def __init__(self, text: str, foreground: str = "#314667", size: float = 15,
                 font: str = "Microsoft YaHei", bold: bool = False,
                 align: Literal["left", "center", "right"] = "center", wrap: bool = False):
        super().__init__()
        if not isinstance(text, str):
            raise ValueError("text 必须为字符串")
        self.text, self.foreground = text, color(foreground)
        self.size, self.font, self.bold = size, font, bold
        if align not in ("left", "center", "right"):
            raise ValueError("align 必须为 left、center 或 right")
        self.align, self.wrap = align, wrap

    def on_binding(self, prop: str, value: object) -> None:
        if prop == "text" and isinstance(value, str):
            self.set_text(value)

    def set_text(self, value: str) -> None:
        self.text = value
        self.dirty = True

    def draw(self) -> Iterable[Primitive]:
        b = self.bounds
        x = b.x + {"left": 0, "center": .5, "right": 1}[self.align] * b.width
        yield Text(self.text, x, b.y if self.wrap else b.y+b.height/2, self.foreground,
                   self.size, self.font, align=self.align, bold=self.bold,
                   width=max(1, round(b.width)) if self.wrap else None)


class Image(Component):
    def __init__(self, src: str | list[str] | tuple[str, ...], fit: str = "cover"):
        super().__init__()
        if fit not in ("cover", "contain"):
            raise ValueError("fit 只支持 cover 或 contain")
        self.fit = fit
        self.on_binding("src", src)

    def on_binding(self, prop: str, value: object) -> None:
        if prop == "src":
            if isinstance(value, str):
                self.paths: tuple[str, ...] = (value,)
            elif isinstance(value, (tuple, list)) and all(isinstance(p, str) for p in value):
                self.paths = tuple(value)
            else:
                raise ValueError("src 应为文件名或候选文件名列表")

    def draw(self) -> Iterable[Primitive]:
        yield Picture(self.bounds, self.paths, self.fit)


class Button(Container):
    focusable = True

    def __init__(self, text: str = "", background: str = "#FFFFFF", foreground: str = "#314667",
                 highlight: str = "#E45285", radius: float = 0, size: float = 15, bold: bool = False, selected: bool = False):
        super().__init__()
        if not isinstance(text, str):
            raise ValueError("text 必须为字符串")
        self.text, self.size, self.radius = text, size, radius
        self.selected = selected
        self.bold = bold
        self.background, self.foreground, self.highlight = map(color, (background, foreground, highlight))

    def on_binding(self, prop: str, value: object) -> None:
        if prop == "selected" and isinstance(value, bool):
            self.selected = value
        if prop == "text" and isinstance(value, str):
            self.text = value
            self.dirty = True

    def draw(self) -> Iterable[Primitive]:
        b = self.bounds
        yield Fill(b, self.highlight if self.focused or self.selected else self.background, self.radius,
                   255 if self.enabled else 125)
        if self.text:
            yield Text(self.text, b.x+b.width/2, b.y+b.height/2,
                       (255, 255, 255) if self.focused or self.selected else self.foreground, self.size, bold=self.bold)


class ImageButton(Button):
    """缩略图与标题共用命中区域，空路径不访问图片资源。"""

    def __init__(self, text: str, src: str, background: str = "#EAF5F7",
                 highlight: str = "#FFE1EA", size: float = 14):
        super().__init__(text, background=background, highlight=highlight, size=size)
        self.src = src

    def on_binding(self, prop: str, value: object) -> None:
        if prop == "src" and isinstance(value, str):
            self.src = value
        else:
            super().on_binding(prop, value)

    def draw(self) -> Iterable[Primitive]:
        b = self.bounds
        yield Fill(Rect(b.x, b.y+5, b.width, b.height-10),
                   self.highlight if self.focused else self.background, 18)
        if self.src:
            yield Picture(Rect(b.x+12, b.y+17, b.width-24, b.height-75), (self.src,), "contain")
        else:
            yield Text("◇", b.x+b.width/2, b.y+b.height/2-16, (146, 189, 201), 38)
        yield Text(self.text, b.x+b.width/2, b.y+b.height-32, self.foreground, self.size, bold=True)


class ImageViewer(Image):
    """缩放和平移仅影响图像，外层容器负责裁剪。"""
    draggable = True

    def __init__(self, src: str, fade: float = 0):
        self.fade = fade
        self.aspect = 0.
        self.reset()
        super().__init__(src, "contain")

    def reset(self) -> None:
        self.zoom = 1.
        self.dx = self.dy = 0.
        self.dirty = True

    def on_binding(self, prop: str, value: object) -> None:
        super().on_binding(prop, value)
        if prop == "src":
            self.age = 0.
            self.reset()

    def update(self, dt: float) -> None:
        if self.age < self.fade:
            self.age += dt
            self.dirty = True

    def handle_event(self, event: UIEvent) -> bool:
        if event.kind == "scroll" and isinstance(event.value, (float, int)):
            self.zoom = min(4., max(1., self.zoom+event.value*.2))
        elif event.kind in ("press", "drag") and event.x is not None and event.y is not None:
            if event.kind == "press":
                self._origin = (event.x-self.dx, event.y-self.dy)
            self.dx, self.dy = event.x-self._origin[0], event.y-self._origin[1]
        else:
            return super().handle_event(event)
        b = self.bounds
        w = min(b.width, b.height*self.aspect) if self.aspect else b.width
        h = w/self.aspect if self.aspect else b.height
        x = max(0., (w*self.zoom-b.width)/2)
        y = max(0., (h*self.zoom-b.height)/2)
        self.dx, self.dy = max(-x, min(x, self.dx)), max(-y, min(y, self.dy))
        self.dirty = True
        return True

    def draw(self) -> Iterable[Primitive]:
        if not self.paths[0]:
            return
        b = self.bounds
        w, h = b.width*self.zoom, b.height*self.zoom
        yield Picture(Rect(b.x+(b.width-w)/2+self.dx, b.y+(b.height-h)/2+self.dy, w, h),
                      self.paths, self.fit, round(255*min(1., self.age/self.fade)) if self.fade else 255)
