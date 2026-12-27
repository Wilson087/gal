"""按运行环境注册扩展，统一构建、布局和遍历组件树。"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from math import isfinite
from pathlib import Path
import runpy
from typing import Protocol

from .component import Button, Component, Container, Image, ImageButton, ImageViewer, Label, Panel, Repeater, UIEvent
from .controls import Slider, Toggle
from .layout import Absolute, AspectRatio, Box, Grid, Horizontal, Layout, Rect, Stack, Vertical
from .render import Renderer
from .scroll import ScrollBar, ScrollView, VirtualGrid, VirtualList


def load_extension(module: Path | None) -> Callable[[UIRuntime], None] | None:
    """只执行可信项目指定的文件一次，返回按运行实例注册的入口。"""
    if module is None:
        return None
    if not module.is_file():
        raise FileNotFoundError(module)
    register = runpy.run_path(str(module)).get("register")
    if not callable(register):
        raise ValueError(f"{module} 缺少 register(ui) 函数")
    return register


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
        for kind in (Container, Panel, Button, Label, Image, ImageButton, ImageViewer, Slider, Toggle, Repeater,
                     ScrollView, ScrollBar, VirtualGrid, VirtualList):
            self.components.register(kind.__name__, kind)
        for layout in (Absolute, AspectRatio, Stack, Horizontal, Vertical, Grid):
            self.layouts.register(layout.__name__, layout)
        self._bounds = Rect(0, 0, 0, 0)
        self.nodes: list[Component] = []
        self.by_id: dict[str, Component] = {}
        self.focus: Component | None = None
        self.hover: Component | None = None
        self.capture: Component | None = None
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

        def build_child(document: Mapping[str, object], values: Mapping[str, object]) -> Component:
            return self.build(document, **_mapping(values))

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
                    if isinstance(flag, dict) and set(flag) == {"bind"} and isinstance(flag["bind"], str):
                        item.bindings[key] = flag["bind"]
                        flag = bindings[flag["bind"]]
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
                    item.populate(build_child)
                if data:
                    raise ValueError(f"不支持的字段: {', '.join(data)}")
                return item
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"{location}: {exc}") from exc

        return node(spec.get("root", spec), "root")

    def show(self, root: Component, bounds: Rect) -> None:
        self.hide()

        try:
            self._arrange(root, bounds)
            self.update(0)
        except Exception:
            self.hide()
            raise

    def relayout(self, bounds: Rect) -> None:
        """修改尺寸、可见性或启用状态后重新计算。"""
        self.cancel_drag()
        if self.nodes:
            self._arrange(self.nodes[0], bounds)

    def _arrange(self, root: Component, bounds: Rect) -> None:
        self._bounds = bounds
        if self.hover:
            if self.focus is self.hover:
                self._focus(None)
            self.hover.handle_event(UIEvent("leave", self.hover))
            self.hover = None
        mounted = {id(node) for node in self.nodes}
        previous = {order for order, _ in self._visible}
        self.nodes.clear()
        self.by_id.clear()
        self._visible.clear()
        self._targets.clear()

        def arrange(item: Component, rect: Rect | None, enabled: bool, clip: Rect | None) -> None:
            order = len(self.nodes)
            if item.id:
                if item.id in self.by_id:
                    raise ValueError(f"重复组件 id: {item.id}")
                self.by_id[item.id] = item
            self.nodes.append(item)
            fresh = id(item) not in mounted
            if fresh:
                item.on_mount()
            item.clip = clip
            regions: dict[int, Rect] = {}
            if item.visible and rect is not None:
                if min(rect.width, rect.height) < 0 or not all(
                        isfinite(v) for v in (rect.x, rect.y, rect.width, rect.height)):
                    raise ValueError(f"{item.id} 布局产生无效矩形 {rect}")
                if fresh or order not in previous or rect != item.bounds:
                    item.bounds = rect
                    item.on_layout()
                item.dirty = True
                self._visible.append((order, item))
                previous.discard(order)
                enabled = enabled and item.enabled
                if enabled and (item.focusable or item.tracks_pointer or item.draggable or "click" in item.events):
                    self._targets.append(item)
                if isinstance(item, Container):
                    regions = {id(child): region for child, region in item.arrange()}
            if isinstance(item, Container):
                for child in item.children:
                    arrange(child, regions.get(id(child)), enabled, item.child_clip(child))

        arrange(root, root.box.resolve(bounds), True, None)
        for order in previous:
            self.renderer.sync(order, ())
        if self.focus not in self._targets:
            self._focus(None)

    def _refresh_scroll(self) -> None:
        if any(isinstance(c, Container) and c.layout_pending for _, c in self._visible):
            self._focus(None)
            self._arrange(self.nodes[0], self._bounds)

    def scroll(self, x: float, y: float, dy: float) -> bool:
        """滚轮从鼠标下的组件向外传递，内层到达边界后交给父容器。"""
        target = self._hit(x, y)
        if target is None:
            return False
        event = UIEvent("scroll", target, x, y, dy)
        while target is not None:
            if target.handle_event(event):
                self._refresh_scroll()
                return True
            target = target.parent
        return False

    def set_value(self, name: str, value: object) -> None:
        changed = False
        for item in self.nodes:
            for prop, binding in item.bindings.items():
                if binding != name:
                    continue
                changed |= item.apply_binding(prop, value)
        if changed:
            self.relayout(self._bounds)

    def update(self, dt: float) -> None:
        self._refresh_scroll()
        for order, item in self._visible:
            item.update(dt)
            if item.dirty:
                self.renderer.sync(order, tuple(item.draw()), item.clip)
                item.dirty = False

    def hide(self) -> None:
        self.cancel_drag()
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
        self._refresh_scroll()
        return next((n for n in reversed(self._targets)
                     if (n.clip is None or n.clip.contains(x, y)) and n.hit_test(x, y)), None)

    def motion(self, x: float, y: float) -> None:
        target = self._hit(x, y)
        if target is not self.hover:
            if self.hover:
                self.hover.handle_event(UIEvent("leave", self.hover, x, y))
            self.hover = target
            if target:
                target.handle_event(UIEvent("enter", target, x, y))
        if target and target.tracks_pointer:
            target.handle_event(UIEvent("move", target, x, y))
        if not target and self.focus:
            parent = self.focus.parent
            if parent and parent.keep_focus and parent.bounds.contains(x, y):
                return
        self._focus(target if target and target.focusable else None)

    def press(self, x: float, y: float) -> bool:
        """按下时捕获可拖动组件，普通按钮仍在按下时激活。"""
        self.cancel_drag()
        target = self._hit(x, y)
        if target and target.draggable:
            self.capture = target
            target.handle_event(UIEvent("press", target, x, y))
            self._refresh_scroll()
            return True
        return self.activate(x, y)

    def drag(self, x: float, y: float) -> None:
        target = self.capture
        if target:
            target.handle_event(UIEvent("drag", target, x, y))
            self._refresh_scroll()

    def cancel_drag(self) -> None:
        target, self.capture = self.capture, None
        if target:
            target.handle_event(UIEvent("release", target))

    def focus_item(self, item: Component) -> None:
        self._refresh_scroll()
        if item in self._targets and item.focusable:
            self._focus(item)

    def clear_focus(self) -> None:
        self._focus(None)

    def step(self, direction: int, *, wrap: bool = False) -> None:
        self._refresh_scroll()
        targets = [item for item in self._targets if item.focusable and (
            item.clip is None or min((r := item.clip.intersect(item.bounds)).width, r.height) > 0)]
        if targets:
            current = targets.index(self.focus) if self.focus in targets else -1
            if wrap and current < 0:
                self._focus(targets[0 if direction > 0 else -1])
            elif wrap:
                self._focus(targets[(current + direction) % len(targets)])
            else:
                self._focus(targets[max(0, min(len(targets)-1, current + direction))])

    def activate(self, x: float | None = None, y: float | None = None) -> bool:
        """返回点击是否被消费，供叠放页面决定是否继续分发。"""
        self._refresh_scroll()
        target = self._hit(x, y) if x is not None and y is not None else self.focus
        if target is None:
            return False
        event = UIEvent("click", target, x, y)
        while target is not None:
            if target.handle_event(event):
                return True
            target = target.parent
        return False
