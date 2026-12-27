"""剧情 UI 适配层。脚本事件与阅读进度独立于布局和绘图后端。"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from math import ceil, sin
from typing import TYPE_CHECKING

from pyglet.graphics import Batch, Group

from core.events import Event, EventBus
from ui import Button, Component, Fill, Label, Primitive, Rect, Repeater, Text, UIEvent, UIRuntime, color
from .spring import approach, enter, tint
from .ui_renderer import PygletRenderer
from .typography import wrap_lines
from ui import Box, ScrollView, Vertical

if TYPE_CHECKING:
    from systems.resource import ResourceManager


class DialogueText(Label):
    """正文由后端按字符换行，超长台词按保守的全角字宽分页。"""

    def __init__(self, text: str, size: float = 18, font: str = "Microsoft YaHei",
                 foreground: str = "#314667", lines: int = 2):
        super().__init__(text, foreground, size, font, align="left", wrap=True)
        if type(lines) is not int or lines < 1 or size <= 0:
            raise ValueError("正文行数和字号必须大于零")
        self.lines = lines

    def pages(self, text: str) -> list[str]:
        columns = max(1, int(self.bounds.width / (ceil(self.size * 96 / 72) + 1)))
        # 仅在页边界切分，让字体后端决定页内折行，避免给打字机插入多余字符。
        pages: list[str] = []
        page: list[str] = []
        available = self.lines
        for line in text.split("\n"):
            if not available:
                pages.append("\n".join(page))
                page, available = [], self.lines
            while len(line) > available * columns:
                end = available * columns
                page.append(line[:end])
                pages.append("\n".join(page))
                line = line[end:]
                page, available = [], self.lines
            page.append(line)
            available -= max(1, ceil(len(line) / columns))
        pages.append("\n".join(page))
        return pages


class ToolButton(Button):
    def __init__(self, text: str, active: bool = False, foreground: str = "#52728F",
                 highlight: str = "#E45285", size: float = 12):
        super().__init__(text, foreground=foreground, highlight=highlight, size=size)
        self.active = active
        self.level = 0.

    def on_binding(self, prop: str, value: object) -> None:
        if prop == "active" and isinstance(value, bool):
            self.active = value
        else:
            super().on_binding(prop, value)

    def update(self, dt: float) -> None:
        level = approach(self.level, self.focused, dt)
        if self.level != level:
            self.level = level
            self.dirty = True

    def draw(self) -> Iterable[Text]:
        b = self.bounds
        fg = self.highlight if self.active else tint(self.foreground, self.highlight, self.level)
        yield Text(self.text, b.x+b.width/2, b.y+b.height/2-round(3*self.level), fg, self.size, bold=True)


class AdvanceMark(Component):
    def __init__(self, finished: bool, foreground: str = "#E45285", size: float = 14):
        super().__init__()
        self.finished = finished
        self.foreground, self.size = color(foreground), size
        self.age = 0.

    def on_binding(self, prop: str, value: object) -> None:
        if prop == "finished" and isinstance(value, bool):
            self.finished = value
            self.age = 0.

    def update(self, dt: float) -> None:
        if self.finished:
            self.age += dt
            self.dirty = True

    def draw(self) -> Iterable[Text]:
        if self.finished:
            b = self.bounds
            yield Text("▼", b.x+b.width/2, b.y+b.height/2-round(3*sin(self.age*5)),
                       self.foreground, self.size, opacity=255 if self.age % 1 < .5 else 155)


class ChoiceButton(Button):
    """只移动绘制内容，悬停、点击始终按布局区域判断。"""

    def __init__(self, text: str, index: int, font: str = "Microsoft YaHei", size: float = 20,
                 background: str = "#FFFDFC", foreground: str = "#314667",
                 highlight: str = "#E45285", radius: float = 26):
        super().__init__(text, background, foreground, highlight, radius, size)
        self.font = font
        self.lines = [text]
        self.delay = min(index, 5) * .055
        self.age = self.level = self.appear = 0.

    def update(self, dt: float) -> None:
        self.age += dt
        level = approach(self.level, self.focused, dt)
        appear = enter((self.age-self.delay)/.28)
        if (self.level, self.appear) != (level, appear):
            self.level, self.appear = level, appear
            self.dirty = True

    def draw(self) -> Iterable[Primitive]:
        b = self.bounds
        x = round(b.x - 35*(1-self.appear) + 10*self.level)
        fg = tint(self.foreground, (255, 255, 255), self.level)
        bg = tint(self.background, self.highlight, self.level)
        if self.focused:
            yield Fill(Rect(x-3, b.y-3, b.width+6, b.height+6), (21, 109, 133), self.radius+3)
        yield Fill(Rect(x, b.y, b.width, b.height), bg, self.radius, round(255*self.appear))
        line_height = ceil(self.size*1.9)
        for i, line in enumerate(self.lines):
            y = b.y+b.height/2+(i-(len(self.lines)-1)/2)*line_height
            yield Text(line, b.x+b.width/2, round(y), fg, self.size, self.font,
                       opacity=round(255*self.appear))


class StoryLayer:
    def __init__(self, batch: Batch, group: Group, width: int, height: int,
                 event_bus: EventBus | None) -> None:
        self._canvas = Rect(0, 0, width, height)
        self._renderer = PygletRenderer(batch, group, height, None)
        self.ui = UIRuntime(self._renderer)
        self._event_bus = event_bus
        self._layout: str | None = None

    def configure(self, resources: ResourceManager, layout: str | None,
                  register: Callable[[UIRuntime], None] | None) -> None:
        self.ui.resources = self._renderer.resources = resources
        self._layout = layout
        if layout and register:
            register(self.ui)

    @property
    def visible(self) -> bool:
        return bool(self.ui.nodes)

    def handle_mouse_motion(self, x: float, y: float) -> None:
        self.ui.motion(x, self._canvas.height-y)


class DialogBox(StoryLayer):
    """底部对话框，负责打字进度、自动阅读和历史记录。"""

    def __init__(self, batch: Batch, ui_group: Group, width: int, height: int,
                 font_name: str | None = None, font_size: int = 18,
                 chars_per_second: float = 60., event_bus: EventBus | None = None) -> None:
        super().__init__(batch, ui_group, width, height, event_bus)
        self._font = font_name or "Microsoft YaHei"
        self._size = font_size
        self._chars_per_second = chars_per_second
        self._age = self._fraction = self._auto_time = 0.
        self.auto_delay = 1.4
        self.box_alpha = 236
        self.auto = False
        self.waiting_choice = False
        self.delay = 0.
        self.cue_label = ""
        self.skipping = False
        self.on_mark: Callable[[str, bool, bool], float] | None = None
        self.on_settle: Callable[[], None] | None = None
        self.marks: tuple[tuple[int, str], ...] = ()
        self.cursor = self._muted_until = 0
        self._page_start = 0
        self.on_read: Callable[[], None] | None = None
        self.voice: str | None = None
        self._current_speaker = self._full_text = ""
        self._pages = [""]
        self._page = self._visible_chars = 0
        self._finished = False
        self._history: list[dict[str, str]] = []
        for cls in (ToolButton, AdvanceMark, DialogueText):
            self.ui.components.register(cls.__name__, cls)
        self.ui.actions.register("auto", lambda event: self.toggle_auto())
        self.on_action: Callable[[str], None] | None = None
        for name in ("save", "load", "settings", "history", "hide"):
            self.ui.actions.register(name, self._tool_action(name))

    def _tool_action(self, name: str) -> Callable[[UIEvent], None]:
        def invoke(event: UIEvent) -> None:
            if self.on_action:
                self.on_action(name)
        return invoke

    def show_text(self, name: str, text: str, voice: str | None = None, *,
                  delay: float = 0., cue_label: str = "",
                  marks: tuple[tuple[int, str], ...] = (), muted_until: int = 0) -> None:
        """显示新对话。若已有未保存文本，先保存到历史。"""
        # 保存上一条到历史
        if self._full_text:
            self._history.append({"speaker": self._current_speaker, "text": self._full_text})
        self.marks, self.cursor, self._muted_until = marks, 0, muted_until
        self._page_start = 0
        self.voice = voice
        self.delay, self.cue_label = delay, cue_label
        self.ui.set_value("cue_label", cue_label)
        self._current_speaker, self._full_text = name, text
        if not self.visible:
            self._mount()
        self.ui.set_value("speaker", name or "旁 白")
        body = self.ui.by_id.get("body")
        self._pages = body.pages(text) if isinstance(body, DialogueText) else [text]
        self._start_page(0)

    def _mount(self) -> None:
        from .dialogue_default import default_dialogue
        self._age = 0.
        values = dict(speaker=self._current_speaker or "旁 白", text="", finished=False,
                      cue_label=self.cue_label, auto=self.auto, auto_label=self.auto_label, opacity=round(self.box_alpha*.72), font=self._font, size=self._size)
        root = (self.ui.load(self._layout, **values) if self._layout
                else self.ui.build(default_dialogue(), **values))
        self.ui.show(root, self._canvas)

    def _start_page(self, page: int) -> None:
        self._page = page
        if page and self._full_text[self._page_start:self._page_start+1] == "\n":
            self._page_start += 1
        self._visible_chars = 0
        self._finished = False
        self._fraction = self._auto_time = 0.
        self.ui.set_value("text", "")
        self.ui.set_value("finished", False)
        self.ui.update(0)

    @property
    def fired(self) -> int:
        """再次存档时也应保留先前已经处理过的一次性音效。"""
        return max(self.cursor, self._muted_until)

    def _advance_marks(self, instant: bool) -> None:
        while self.cursor < len(self.marks):
            at, name = self.marks[self.cursor]
            if at > self._page_start+self._visible_chars:
                break
            self.cursor += 1
            if self.on_mark:
                wait = self.on_mark(name, instant, self.cursor <= self._muted_until)
                if not instant:
                    self.delay = max(self.delay, wait)
                    if wait > 0:
                        break

    def update_visuals(self, dt: float) -> None:
        """选项出现时继续更新工具栏和淡入，暂停正文计时。"""
        if self._age < .32:
            self._age += dt
            self.ui.set_value("opacity", round(self.box_alpha * (.72 + .28 * enter(self._age/.32))))
        self.ui.update(dt)

    def update(self, dt: float) -> None:
        if not self.visible:
            return
        if self.delay > 0:
            elapsed = min(dt, self.delay)
            self.delay -= elapsed
            self.update_visuals(elapsed)
            dt -= elapsed
            if dt <= 0:
                return
        text = self._pages[self._page]
        if self._finished:
            self._auto_time += dt
            if self.auto and self._auto_time >= self.auto_delay + len(text) * .045:
                self._auto_time = 0
                self.handle_click(0, 0)
        else:
            self._fraction += dt * self._chars_per_second
            count = int(self._fraction + 1e-9)
            self._fraction -= count
            target = min(len(text), self._visible_chars + count)
            while self.cursor < len(self.marks) and self.marks[self.cursor][0] <= self._page_start+target:
                self._visible_chars = max(self._visible_chars, self.marks[self.cursor][0]-self._page_start)
                self._advance_marks(False)
                if self.delay:
                    target = self._visible_chars
                    break
            if target >= len(text) and not self.delay:
                self.finish(natural=True)
                if self._event_bus and self.is_finished():
                    self._event_bus.emit(Event.DIALOGUE_COMPLETE)
            elif count:
                self._visible_chars = target
                self.ui.set_value("text", text[:target])
        self.update_visuals(dt)

    def is_finished(self) -> bool:
        return self._finished and self._page == len(self._pages)-1

    def finish(self, *, last_page: bool = False, natural: bool = False) -> None:
        """补完本页，快进和恢复分支时直接定位最后一页。"""
        self.delay = 0.
        if last_page:
            self._page = len(self._pages)-1
            self._page_start = len(self._full_text)-len(self._pages[-1])
        text = self._pages[self._page]
        self._visible_chars = len(text)
        self._advance_marks(not natural)
        if not natural and self.on_settle:
            self.on_settle()
        newly_finished = not self._finished or last_page
        self._finished = True
        if newly_finished and self.is_finished() and self.on_read:
            self.on_read()
        self.ui.set_value("text", text)
        self.ui.set_value("finished", True)
        self.ui.update(0)

    def handle_click(self, x: float, y: float) -> None:
        if not self._finished:
            self.finish()
        elif self._page+1 < len(self._pages):
            self._page_start += len(self._pages[self._page])
            self._start_page(self._page+1)
        elif self._event_bus:
            self._event_bus.emit(Event.DIALOGUE_NEXT)

    def activate_tool(self, x: float, y: float) -> bool:
        return self.ui.press(x, self._canvas.height-y)

    def record_choice(self, text: str) -> None:
        if self._full_text:
            self._history.append({"speaker": self._current_speaker, "text": self._full_text})
            self._full_text = ""
        self._history.append({"speaker": "已选择", "text": "▶ " + text, "kind": "choice"})

    def get_history(self) -> list[dict[str, str]]:
        return list(self._history)

    def history_with_current(self) -> list[dict[str, str]]:
        entries = self.get_history()
        if self._full_text:
            entries.append({"speaker": self._current_speaker, "text": self._full_text})
        return entries

    def set_auto(self, active: bool) -> None:
        self.auto = active
        self._auto_time = 0
        self.ui.set_value("auto", active)
        self.ui.set_value("auto_label", self.auto_label)

    @property
    def auto_label(self) -> str:
        if self.waiting_choice:
            return "等待选择"
        return "快进中" if self.skipping else "自动中" if self.auto else "自动"

    def wait_for_choice(self, waiting: bool) -> None:
        self.waiting_choice = waiting
        self._auto_time = 0.
        self.ui.set_value("auto_label", self.auto_label)

    def toggle_auto(self) -> None:
        if not self.waiting_choice:
            self.set_auto(not self.auto)

    def set_opacity(self, value: float) -> None:
        self.box_alpha = round(255*value)
        self.ui.set_value("opacity", self.box_alpha)
        self.ui.update(0)

    def set_speed(self, chars_per_second: float) -> None:
        self._chars_per_second = chars_per_second

    def show(self) -> None:
        if not self.visible:
            self._mount()
            self.ui.set_value("text", self._pages[self._page][:self._visible_chars])
            self.ui.set_value("finished", self._finished)
            self.ui.update(0)

    def conceal(self) -> None:
        """临时隐藏文字，不推进剧情或向历史重复写入。"""
        self.ui.hide()

    def hide(self) -> None:
        # 保存当前文本到历史（防止切换场景时丢失）
        self.reset(self.history_with_current())

    def reset(self, history: list[dict[str, str]] | None = None) -> None:
        self.conceal()
        self.marks = ()
        self.cursor = 0
        self.auto = self._finished = False
        self.delay = 0.
        self.cue_label = ""
        self._current_speaker = self._full_text = ""
        self._pages = [""]
        self._page = self._visible_chars = 0
        self.voice = None
        self._history = list(history or [])


class ChoiceMenu(StoryLayer):
    """脚本选项保留原始顺序和 tag，绘制与命中测试交给 UI 树。"""

    def __init__(self, batch: Batch, ui_group: Group, width: int, height: int,
                 font_name: str | None = None, font_size: int = 20,
                 event_bus: EventBus | None = None) -> None:
        super().__init__(batch, ui_group, width, height, event_bus)
        self._font = font_name or "Microsoft YaHei"
        self._size = font_size
        self._scroll: ScrollView | None = None
        self.on_visibility: Callable[[bool], None] | None = None
        self._choices: list[tuple[str, object]] = []
        self.ui.components.register("ChoiceButton", ChoiceButton)
        self.ui.actions.register("select", self._select)

    def show(self, choices: Sequence[tuple[str, object]] | None = None) -> None:
        from .dialogue_default import default_choices
        if choices is not None:
            self._choices = list(choices)
        if not self._choices:
            self.hide()
            return
        rows = [dict(index=i, text=text, font=self._font, size=self._size)
                for i, (text, _) in enumerate(self._choices)]
        root = (self.ui.load(self._layout, choices=rows) if self._layout
                else self.ui.build(default_choices(), choices=rows))
        self._scroll = None
        if isinstance(root, Repeater) and isinstance(root.layout, Vertical):
            area = root.box.resolve(self._canvas)
            for child in root.children:
                if isinstance(child, ChoiceButton):
                    box = child.box.resolve(area)
                    child.lines = wrap_lines(child.text, box.width-56, child.font, child.size)
                    child.box = Box(width=box.width, height=max(box.height, len(child.lines)*ceil(child.size*1.9)+16))
            height = sum(c.box.resolve(area).height for c in root.children) + root.layout.gap*(len(rows)-1)
            if height > 300:
                view = self._scroll = ScrollView(step=68)
                view.box = Box(area.x-40, 48, area.width+80, 436)
                root.box = Box(40, 5, area.width, height)
                view.add(root)
                root = view
        self.ui.show(root, self._canvas)
        if self.on_visibility:
            self.on_visibility(True)

    def hide(self) -> None:
        self.ui.hide()
        if self.on_visibility:
            self.on_visibility(False)

    def update(self, dt: float) -> None:
        self.ui.update(dt)

    def handle_key(self, direction: int) -> None:
        if self._scroll and (direction or self.ui.focus is None):
            buttons = self._scroll.children[0]
            if isinstance(buttons, Repeater):
                items = buttons.children
                i = items.index(self.ui.focus) if self.ui.focus in items else -1
                target = items[max(0, min(len(items)-1, i+direction))]
                b, v = target.bounds, self._scroll.bounds
                delta = min(0., b.y-v.y-4) or max(0., b.y+b.height-v.y-v.height+4)
                self._scroll.scroll_to(self._scroll.offset+delta)
                self.ui.focus_item(target)
        elif direction or self.ui.focus is None:
            self.ui.step(direction or 1)
        else:
            self.ui.activate()

    def handle_click(self, x: float, y: float) -> bool:
        return self.ui.press(x, self._canvas.height-y)

    def _select(self, event: UIEvent) -> None:
        index = Repeater.index_of(event.target)
        tag = self._choices[index][1]
        self.hide()
        if self._event_bus:
            self._event_bus.emit("choice_selected", index=index, tag=tag)
