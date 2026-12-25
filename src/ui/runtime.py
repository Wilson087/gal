"""按运行环境注册扩展，统一构建、布局和遍历组件树。"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from math import isfinite
from typing import Protocol

from .component import Button, Component, Container, Image, Label, Panel, UIEvent
from .layout import Absolute, Box, Grid, Horizontal, Layout, Rect, Stack, Vertical
from .render import Renderer


class Reader(Protocol):
    def read_json(self, path: str) -> dict[str, object]: ...


class Registry[T]:
    def __init__(self) -> None:
        self._items: dict[str, T] = {}

    def register(self, name: str, item: T) -> None:
        if name in self._items:
            raise ValueError(f"重复注册 {name!r}")
        self._items[name] = item

    def get(self, name: str) -> T:
        if name not in self._items:
            raise ValueError(f"未注册的名称 {name!r}")
        return self._items[name]


def _mapping(value: object) -> dict[str, object]:
    if not isinstance(value, Mapping) or not all(isinstance(k, str) for k in value):
        raise ValueError("需要字符串键的字典")
    return dict(value)


class UIRuntime:
    def __init__(self, renderer: Renderer, resources: Reader | None = None) -> None:
        self.renderer, self.resources = renderer, resources
        self.components = Registry[type[Component]]()
        self.layouts = Registry[type[Layout]]()
        self.actions = Registry[Callable[[UIEvent], None]]()
        for kind in (Container, Panel, Button, Label, Image):
            self.components.register(kind.__name__, kind)
        for layout in (Absolute, Stack, Horizontal, Vertical, Grid):
            self.layouts.register(layout.__name__, layout)
        self.nodes: list[Component] = []
        self.by_id: dict[str, Component] = {}
        self.focus: Component | None = None
        self.hover: Component | None = None
        self._visible: list[tuple[int, Component]] = []
        self._targets: list[Component] = []

    def load(self, path: str, **bindings: object) -> Component:
        if self.resources is None:
            raise ValueError("加载 JSON 需要资源管理器")
        try:
            return self.build(self.resources.read_json(path), **bindings)
        except ValueError as exc:
            raise ValueError(f"{path}: {exc}") from exc

    def build(self, spec: Mapping[str, object], **bindings: object) -> Component:
        """支持直接传入根节点，或传入含 styles、root 的文档。"""
        if "root" in spec:
            unexpected = spec.keys() - {"styles", "root"}
            if unexpected:
                raise ValueError(f"未识别的文档字段: {sorted(unexpected)}")
        styles = _mapping(spec.get("styles", {}))

        def style(value: object, seen: tuple[str, ...] = ()) -> dict[str, object]:
            if isinstance(value, str):
                if value in seen or value not in styles:
                    raise ValueError(f"样式不存在或循环引用: {value}")
                return style(styles[value], (*seen, value))
            data = _mapping(value)
            if "extends" in data:
                return style(data.pop("extends"), seen) | data
            return data

        def node(raw: object, location: str) -> Component:
            try:
                data = _mapping(raw)
                kind = data.pop("type")
                cls = self.components.get(kind) if isinstance(kind, str) else kind
                if not isinstance(cls, type) or not issubclass(cls, Component):
                    raise TypeError("type 需要组件名或 Component 子类")
                appearance = style(data.pop("style", {}))
                box = Box.take(appearance)
                props = appearance | _mapping(data.pop("props", {}))
                sources = {}
                for k, value in props.items():
                    if isinstance(value, dict) and set(value) == {"bind"}:
                        if not isinstance(value["bind"], str):
                            raise ValueError("bind 需要数据名")
                        sources[k] = value["bind"]
                        props[k] = bindings[value["bind"]]
                item = cls.from_dict(props)
                item.bindings = sources
                item.box = box
                identity = data.pop("id", "")
                if not isinstance(identity, str):
                    raise TypeError("id 必须为字符串")
                item.id = identity
                for key in ("visible", "enabled"):
                    flag = data.pop(key, True)
                    if not isinstance(flag, bool):
                        raise ValueError(f"{key} 必须为布尔值")
                    setattr(item, key, flag)
                for event, handler in _mapping(data.pop("events", {})).items():
                    if isinstance(handler, str):
                        handler = self.actions.get(handler)
                    if not callable(handler):
                        raise TypeError(f"{event} 需要已注册的动作名或函数")
                    item.events[event] = handler
                if isinstance(item, Container):
                    if "layout" in data:
                        options = _mapping(data.pop("layout"))
                        name = options.pop("type")
                        factory = self.layouts.get(name) if isinstance(name, str) else name
                        if not isinstance(factory, type) or not issubclass(factory, Layout):
                            raise TypeError("layout.type 需要布局名或 Layout 子类")
                        item.layout = factory(**options)
                    children = data.pop("children", [])
                    if not isinstance(children, list):
                        raise ValueError("children 必须是列表")
                    for i, child in enumerate(children):
                        item.add(node(child, f"{location}.children[{i}]"))
                if data:
                    raise ValueError(f"不支持的字段: {', '.join(data)}")
                return item
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"{location}: {exc}") from exc

        return node(spec.get("root", spec), "root")

    def show(self, root: Component, bounds: Rect) -> None:
        self.hide()

        def mount(item: Component) -> None:
            if item.id:
                if item.id in self.by_id:
                    raise ValueError(f"重复组件 id: {item.id}")
                self.by_id[item.id] = item
            self.nodes.append(item)
            item.on_mount()
            if isinstance(item, Container):
                for child in item.children:
                    mount(child)

        try:
            mount(root)
            self.relayout(bounds)
            self.update(0)
        except Exception:
            self.hide()
            raise

    def relayout(self, bounds: Rect) -> None:
        """修改尺寸、可见性或启用状态后重新计算，布局策略只看可见子项。"""
        self._visible.clear()
        self._targets.clear()
        self.renderer.clear()

        def arrange(item: Component, rect: Rect, enabled: bool) -> None:
            if not item.visible:
                return
            if min(rect.width, rect.height) < 0 or not all(
                    isfinite(v) for v in (rect.x, rect.y, rect.width, rect.height)):
                raise ValueError(f"{item.id} 布局产生无效矩形 {rect}")
            item.bounds = rect
            item.on_layout()
            item.dirty = True
            self._visible.append((len(self._visible), item))
            enabled = enabled and item.enabled
            if enabled and (item.focusable or "click" in item.events):
                self._targets.append(item)
            if isinstance(item, Container):
                children = [c for c in item.children if c.visible]
                rectangles = item.layout.calculate(rect, [c.box for c in children])
                for child, region in zip(children, rectangles, strict=True):
                    arrange(child, region, enabled)

        if self.nodes:
            arrange(self.nodes[0], self.nodes[0].box.resolve(bounds), True)
        if self.focus not in self._targets:
            self._focus(None)
        self.hover = None

    def set_value(self, name: str, value: object) -> None:
        for item in self.nodes:
            for prop, binding in item.bindings.items():
                if binding == name:
                    item.on_binding(prop, value)
                    item.dirty = True

    def update(self, dt: float) -> None:
        for order, item in self._visible:
            item.update(dt)
            if item.dirty:
                self.renderer.sync(order, tuple(item.draw()))
                item.dirty = False

    def hide(self) -> None:
        self._focus(None)
        self.hover = None
        for item in reversed(self.nodes):
            item.on_unmount()
        self.renderer.clear()
        self.nodes.clear()
        self.by_id.clear()
        self._visible.clear()
        self._targets.clear()

    def _focus(self, target: Component | None) -> None:
        if self.focus is target:
            return
        if self.focus:
            self.focus.focused = False
            self.focus.dirty = True
        self.focus = target
        if target:
            target.focused = target.dirty = True

    def _hit(self, x: float, y: float) -> Component | None:
        return next((n for n in reversed(self._targets) if n.hit_test(x,y)), None)

    def motion(self, x: float, y: float) -> None:
        target = self._hit(x, y)
        if target is not self.hover:
            if self.hover:
                self.hover.handle_event(UIEvent("leave", self.hover, x, y))
            self.hover = target
            if target:
                target.handle_event(UIEvent("enter", target, x, y))
        if not target and self.focus:
            parent = self.focus.parent
            if parent and parent.keep_focus and parent.bounds.contains(x, y):
                return
        self._focus(target)

    def step(self, direction: int) -> None:
        if self._targets:
            current = self._targets.index(self.focus) if self.focus else -1
            self._focus(self._targets[max(0, min(len(self._targets)-1, current + direction))])

    def activate(self, x: float | None = None, y: float | None = None) -> None:
        target = self._hit(x, y) if x is not None and y is not None else self.focus
        if target is None:
            return
        event = UIEvent("click", target, x, y)
        while target is not None:
            if target.handle_event(event):
                break
            target = target.parent
