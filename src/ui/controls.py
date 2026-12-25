"""通用数值滑块与二选一开关。控件通过 change 事件交回值。"""
from collections.abc import Iterable
from math import isfinite

from .component import Component, UIEvent
from .layout import Rect
from .render import Ellipse, Fill, Primitive, Text, color


class Slider(Component):
    draggable = True

    def __init__(self, label: str, value: float, limits: tuple[float, float] = (0, 1),
                 unit: str = "%", accent: str = "#149BAF", delay: float = 0):
        super().__init__()
        self.label = label
        self.unit = unit
        self.low, self.high = limits
        if not self.low < self.high:
            raise ValueError("滑块上限必须大于下限")
        self.accent = color(accent)
        self.current = self._clamp(value)
        self.pressed = False
        self.progress = 0.
        self.delay = delay
        self.elapsed = -delay

    def on_layout(self) -> None:
        self.progress = 0.
        self.elapsed = -self.delay

    def _clamp(self, value: float) -> float:
        if not isfinite(value):
            raise ValueError("滑块值必须为有限数字")
        return max(self.low, min(self.high, value))

    def set_value(self, value: float) -> None:
        value = self._clamp(value)
        if self.current != value:
            self.current = value
            self.dirty = True
            self.handle_event(UIEvent("change", self, value=value))

    def on_binding(self, prop: str, value: object) -> None:
        if prop == "value" and isinstance(value, (int, float)):
            self.current = self._clamp(value)
            self.dirty = True

    @property
    def track(self) -> Rect:
        b = self.bounds
        return Rect(b.x + b.width*.25, b.y + b.height/2 - 2.5, b.width*.57, 5)

    @property
    def knob_x(self) -> float:
        return self.track.x + self.track.width * (self.current-self.low)/(self.high-self.low)

    def hit_test(self, x: float, y: float) -> bool:
        t = self.track
        return t.x-10 <= x <= t.x+t.width+10 and abs(t.y+2.5-y) <= 14

    def handle_event(self, event: UIEvent) -> bool:
        if event.kind == "release":
            self.pressed = False
            self.dirty = True
            return True
        if event.kind in ("press", "drag") and event.x is not None:
            self.pressed = True
            self.dirty = True
            self.progress = 1
            t = self.track
            if t.width and (event.kind != "press" or abs(event.x-self.knob_x) > 10):
                self.set_value(self.low + (event.x-t.x) / t.width * (self.high-self.low))
            return True
        return super().handle_event(event)

    def update(self, dt: float) -> None:
        if self.progress < 1:
            self.elapsed += dt
            self.progress = 1 - (1-max(0., min(1., self.elapsed/.32)))**3
            self.dirty = True

    def draw(self) -> Iterable[Primitive]:
        b, t = self.bounds, self.track
        y = b.y + b.height/2
        value = (f"{round(self.current*100)}%" if self.unit == "%" else
                 f"{self.current:.1f} {self.unit}" if self.unit else str(round(self.current)))
        yield Text(self.label, b.x, y, (49, 70, 103), align="left")
        yield Fill(t, (215, 230, 237))
        x = t.x + (self.knob_x-t.x)*self.progress
        yield Fill(Rect(t.x, t.y, x-t.x, t.height), (93, 203, 206))
        yield Ellipse(x, y, 10, 10, (228, 82, 133) if self.pressed else self.accent)
        yield Text(value, b.x+b.width, y, self.accent, align="right")


class Toggle(Component):
    focusable = True

    def __init__(self, label: str, value: bool, accent: str = "#149BAF"):
        super().__init__()
        self.label, self.value, self.accent = label, value, color(accent)

    def on_binding(self, prop: str, value: object) -> None:
        if prop == "value" and isinstance(value, bool):
            self.value = value
            self.dirty = True

    def _button(self, enabled: bool) -> Rect:
        b = self.bounds
        width = (b.width - 7)/2
        return Rect(b.x if enabled else b.x+width+7, b.y+b.height-35, width, 35)

    def hit_test(self, x: float, y: float) -> bool:
        return any(self._button(v).contains(x, y) for v in (True, False))

    def handle_event(self, event: UIEvent) -> bool:
        if event.kind == "click":
            value = not self.value if event.x is None else event.x < self.bounds.x + self.bounds.width/2
            if self.value != value:
                self.value = value
                self.dirty = True
                self.handle_event(UIEvent("change", self, value=value))
            return True
        return super().handle_event(event)

    def draw(self) -> Iterable[Primitive]:
        yield Text(self.label, self.bounds.x, self.bounds.y+14, (49,70,103), 14, align="left", bold=True)
        for value, title in ((True, "开启"), (False, "关闭")):
            rect = self._button(value)
            active = self.value == value
            yield Fill(rect, self.accent if active else (231,239,241), 10)
            yield Text(title, rect.x+rect.width/2, rect.y+17.5,
                       (255,255,255) if active else (82,114,143), 12)
