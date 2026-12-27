"""纵向滚动、滚动条和按可视范围复用模板的列表。"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Mapping
from math import isfinite

from .component import Component, Container, UIEvent
from .layout import Rect
from .render import Fill, color


class ScrollView(Container):
    """正偏移向下，滚轮向上时偏移减小。直接子项中的滚动条固定在右侧。"""
    tracks_pointer = True

    def __init__(self, step: float = 48, start_at_end: bool = False):
        super().__init__()
        if not isfinite(step) or step <= 0:
            raise ValueError("滚动步长应为正数")
        self.step = step
        self.offset = self.maximum = 0.
        self._at_end = start_at_end
        self.viewport = self.bounds

    def child_clip(self, child: Component) -> Rect:
        area = self.bounds if isinstance(child, ScrollBar) else self.viewport
        return area if self.clip is None else self.clip.intersect(area)

    def scroll_to(self, offset: float) -> bool:
        if not isfinite(offset):
            raise ValueError("滚动位置必须为有限数")
        offset = max(0., min(self.maximum, offset))
        if self.offset == offset:
            return False
        self.offset = offset
        self.layout_pending = True
        self.handle_event(UIEvent("change", self, value=offset))
        return True

    def _extent(self, height: float) -> None:
        self.maximum = max(0., height - self.viewport.height)
        self.offset = self.maximum if self._at_end else min(self.offset, self.maximum)
        self._at_end = False

    def _content(self) -> list[tuple[Component, Rect]]:
        children = [c for c in self.children if c.visible and not isinstance(c, ScrollBar)]
        boxes = self.layout.calculate(self.viewport, [c.box for c in children])
        self._extent(max((b.y+b.height-self.viewport.y for b in boxes), default=0.))
        return [(child, Rect(b.x, b.y-self.offset, b.width, b.height))
                for child, b in zip(children, boxes, strict=True)]

    def arrange(self) -> list[tuple[Component, Rect]]:
        bars = [c for c in self.children if isinstance(c, ScrollBar) and c.visible]
        if len(bars) > 1:
            raise ValueError("一个滚动区只能包含一条纵向滚动条")
        b = self.bounds
        width = 0.
        if bars:
            width = min(b.width, 24 if bars[0].box.width == "100%" else bars[0].box.resolve(b).width)
        self.viewport = Rect(b.x, b.y, b.width-width, b.height)
        result = self._content()
        if bars and self.maximum > 0:
            result.append((bars[0], Rect(b.x+b.width-width, b.y, width, b.height)))
        self.layout_pending = False
        return result

    def handle_event(self, event: UIEvent) -> bool:
        if event.kind == "scroll" and isinstance(event.value, (float, int)):
            return self.scroll_to(self.offset - event.value*self.step)
        return super().handle_event(event)


class ScrollBar(Component):
    draggable = True
    tracks_pointer = True

    def __init__(self, track: str = "#E1EEF2", accent: str = "#149BAF",
                 highlight: str = "#E45285", minimum: float = 36):
        super().__init__()
        if not isfinite(minimum) or minimum <= 0:
            raise ValueError("滑块最小高度应为正数")
        self.track, self.accent, self.highlight = map(color, (track, accent, highlight))
        self.minimum = minimum
        self._grab = 0.
        self.pressed = self.hovered = False

    @property
    def view(self) -> ScrollView:
        if not isinstance(self.parent, ScrollView):
            raise ValueError("ScrollBar 需要直接放在 ScrollView 或 VirtualList 内")
        return self.parent

    @property
    def thumb(self) -> Rect:
        b, view = self.bounds, self.view
        height = min(b.height, max(self.minimum, b.height**2 / (b.height+view.maximum or 1)))
        y = b.y + (b.height-height)*view.offset/(view.maximum or 1)
        return Rect(b.x, y, b.width, height)

    def handle_event(self, event: UIEvent) -> bool:
        if event.kind in ("enter", "leave"):
            self.hovered = event.kind == "enter"
            self.dirty = True
        if event.kind == "release":
            self.pressed = False
            self.dirty = True
            return True
        if event.kind in ("press", "drag") and event.y is not None:
            t = self.thumb
            if event.kind == "press":
                dy = event.y-t.y
                self._grab = dy if 0 <= dy < t.height else t.height/2
                self.pressed = self.dirty = True
            travel = self.bounds.height-t.height
            if travel > 0:
                self.view.scroll_to(self.view.maximum*(event.y-self.bounds.y-self._grab)/travel)
            return True
        return super().handle_event(event)

    def draw(self) -> Iterable[Fill]:
        b, t = self.bounds, self.thumb
        w = min(8, b.width)
        x = b.x+(b.width-w)/2
        yield Fill(Rect(x, b.y, w, b.height), self.track, w/2)
        yield Fill(Rect(x, t.y, w, t.height), self.highlight if self.pressed or self.hovered else self.accent,
                   min(w, t.height)/2)


type Builder = Callable[[Mapping[str, object], Mapping[str, object]], Component]


class VirtualList(ScrollView):
    """用累计高度二分定位首行，按需生成一屏组件，滚动时重新绑定行数据。"""

    columns = 1
    gap = 0.

    def __init__(self, items: list[dict[str, object]], template: dict[str, object],
                 row_height: float = 72, height_key: str = "", step: float = 48,
                 start_at_end: bool = False):
        super().__init__(step, start_at_end)
        if not isinstance(items, list) or not isinstance(template, dict):
            raise ValueError("VirtualList 需要 items 列表和 template 文档")
        self.items, self.template = items, template
        self._height_key = height_key
        self._starts = [0.]
        for i, row in enumerate(items):
            if not isinstance(row, dict):
                raise ValueError("每一行必须是字典")
            h = row.get(height_key, row_height) if height_key else row_height
            if not isinstance(h, (int, float)) or not isfinite(h) or h <= 0:
                raise ValueError("行高必须为有限正数")
            if i % self.columns == 0:
                self._starts.append(self._starts[-1]+h)
        self.first = 0
        self.rows: list[Component] = []
        self._indices: list[int] = []
        self._build: Builder | None = None

    def populate(self, build: Builder) -> None:
        if any(not isinstance(child, ScrollBar) for child in self.children):
            raise ValueError("VirtualList 只接受行模板及滚动条")
        self._build = build

    @staticmethod
    def _bind(node: Component, row: dict[str, object]) -> None:
        for prop, name in node.bindings.items():
            node.apply_binding(prop, row[name])
        if isinstance(node, Container):
            for child in node.children:
                VirtualList._bind(child, row)

    def refresh_heights(self) -> None:
        """模板首次布局后按实测尺寸修正高度，保留贴底状态。"""
        if not self._height_key:
            return
        self._at_end = self.offset == self.maximum
        self._starts = [0.]
        for row in self.items:
            h = row[self._height_key]
            if not isinstance(h, (float, int)) or h <= 0 or not isfinite(h):
                raise ValueError("无效行高")
            self._starts.append(self._starts[-1]+h)
        self._indices = [-1]*len(self.rows)
        self.layout_pending = True

    def update_row(self, index: int, **values: object) -> None:
        """局部更新一行的绑定。高度索引在构建时确定，变更行高需要重建列表。"""
        if not 0 <= index < len(self.items):
            raise IndexError(index)
        if self._height_key and self._height_key in values:
            raise ValueError("更新行高需要重建列表")
        self.items[index].update(values)
        if index in self._indices:
            self._bind(self.rows[self._indices.index(index)], self.items[index])

    def reveal(self, index: int) -> None:
        """让指定行进入可见区域，已经可见时保持滚动位置。"""
        if not 0 <= index < len(self.items):
            raise IndexError(index)
        line = index // self.columns
        top, bottom = self._starts[line:line+2]
        if top < self.offset:
            self.scroll_to(top)
        elif bottom > self.offset+self.viewport.height:
            self.scroll_to(max(top, bottom-self.viewport.height))

    def index_of(self, target: Component) -> int:
        while target.parent is not self:
            if target.parent is None:
                raise ValueError("组件不在列表内")
            target = target.parent
        return self.first + self.rows.index(target)

    def _content(self) -> list[tuple[Component, Rect]]:
        b = self.viewport
        self._extent(self._starts[-1])
        first = max(0, bisect_right(self._starts, self.offset)-1)
        end = bisect_left(self._starts, self.offset+b.height)
        first *= self.columns
        capacity = min(len(self.items), end*self.columns) - first
        width = max(0., (b.width+self.gap)/self.columns-self.gap)
        if self._build is None:
            raise ValueError("VirtualList 需要通过 populate 提供行构建器")
        while len(self.rows) < capacity:
            index = first+len(self.rows)
            row = self._build(self.template, self.items[index])
            self.add(row)
            self.rows.append(row)
            self._indices.append(index)
        regions: list[tuple[Component, Rect]] = []
        for pos in range(capacity):
            row = self.rows[pos]
            index = first + pos
            if index != self._indices[pos]:
                self._bind(row, self.items[index])
                self._indices[pos] = index
            line, col = divmod(index, self.columns)
            y = b.y+self._starts[line]-self.offset
            regions.append((row, Rect(b.x+col*(width+self.gap), y, width,
                                      self._starts[line+1]-self._starts[line])))
        self.first = first
        return regions


class VirtualGrid(VirtualList):
    """按行回收等高格子，事件索引仍对应一维数据。"""

    def __init__(self, items: list[dict[str, object]], template: dict[str, object],
                 columns: int = 3, row_height: float = 240, gap: float = 16, step: float = 80):
        if type(columns) is not int or columns < 1 or gap < 0 or not isfinite(gap):
            raise ValueError("网格列数必须为正整数，列间距不能为负")
        self.columns, self.gap = columns, gap
        super().__init__(items, template, row_height, step=step)
