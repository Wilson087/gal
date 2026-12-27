"""剧情历史与通用滚动列表的适配。记录按时间顺序展示，打开时定位到最新一条。"""
from math import ceil

from pyglet.graphics import Batch, Group

from ui import Label, ScrollView, VirtualList
from .typography import wrap_lines
from .dialogue import StoryLayer


def default_backlog() -> dict[str, object]:
    return {"type": "Panel", "style": {"x": 64, "y": 36, "width": 1152, "height": 648,
                                       "radius": 24, "opacity": 248},
            "children": [
                {"type": "Label", "style": {"x": 46, "y": 12, "height": 64, "width": 800,
                                           "foreground": "#E45285", "size": 20, "align": "left"},
                 "props": {"text": {"bind": "title"}}},
                {"type": "VirtualList", "id": "history",
                 "style": {"x": 46, "y": 94, "width": 1060, "height": 456},
                 "props": {"items": {"bind": "entries"}, "start_at_end": True, "height_key": "height",
                           "template": {"type": "Container", "children": [
                               {"type": "Label", "style": {"width": 150, "height": 62,
                                                          "foreground": "#149BAF", "bold": True},
                                "props": {"text": {"bind": "speaker"}}},
                               {"type": "Label", "style": {"x": 186, "y": 13, "width": 820,
                                                          "align": "left", "wrap": True},
                                "props": {"text": {"bind": "text"}, "font": {"bind": "font"},
                                          "size": {"bind": "size"}}}]}},
                 "children": [{"type": "ScrollBar", "style": {"width": 24}}]},
                {"type": "Button", "style": {"x": 912, "y": 577, "width": 186, "height": 44,
                                            "radius": 18, "background": "#149BAF", "foreground": "#FFFFFF"},
                 "props": {"text": "回到最新"}, "events": {"click": "latest"}}]}


class BacklogViewer(StoryLayer):
    def __init__(self, batch: Batch, ui_group: Group, width: int, height: int,
                 font_name: str | None = None, font_size: int = 15):
        super().__init__(batch, ui_group, width, height, None)
        self._font = font_name or "Microsoft YaHei"
        self._size = font_size
        self._entries: list[dict[str, str]] = []
        self.ui.actions.register("latest", lambda event: self.jump(True))
        self.ui.actions.register("earliest", lambda event: self.jump(False))
        self.ui.actions.register("back", lambda event: self.hide())

    @property
    def view(self) -> ScrollView:
        view = self.ui.by_id.get("history")
        if not isinstance(view, ScrollView):
            raise ValueError("回看布局需要 id 为 history 的滚动容器")
        return view

    def show(self, history: list[dict[str, str]] | None = None) -> None:
        if history is not None:
            self._entries = history
        entries: list[dict[str, object]] = []
        # 复用一屏的文本对象，长篇读档后也不必创建几百个隐藏标签。
        for i, entry in enumerate(self._entries):
            text = entry.get("text", "")
            speaker = entry.get("speaker", "")
            entries.append(dict(number=f"{i+1:03d}", speaker=speaker or "旁白", text=text,
                                narrator=not speaker, font=self._font, size=self._size,
                                height=76))
        values = dict(title="对话回看   /   HISTORY" if entries else "对话回看   /   暂无历史记录",
                      count=f"共 {len(entries)} 条", entries=entries, empty=not entries)
        root = (self.ui.load(self._layout, **values) if self._layout
                else self.ui.build(default_backlog(), **values))
        self.ui.show(root, self._canvas)
        view = self.view
        if isinstance(view, VirtualList) and view.rows:
            body = next((n for n in self.ui.nodes if isinstance(n, Label)
                         and n.bindings.get("text") == "text"), None)
            if body:
                for row in entries:
                    lines = wrap_lines(str(row["text"]), body.bounds.width, body.font, body.size)
                    row["text"] = "\n".join(lines)
                    row["height"] = max(76, len(lines)*ceil(body.size*1.9)+24)
                view.refresh_heights()
                self.ui.relayout(self._canvas)
                self.ui.update(0)
        if not isinstance(self.ui.by_id.get("history"), ScrollView):
            self.hide()
            raise ValueError("回看布局需要 id 为 history 的滚动容器")

    def hide(self) -> None:
        self.ui.hide()

    def update(self, dt: float) -> None:
        self.ui.update(dt)

    def jump(self, latest: bool) -> None:
        self.view.scroll_to(self.view.maximum if latest else 0.)

    def page(self, direction: int) -> None:
        if direction < 0 and self.view.offset >= self.view.maximum:
            self.hide()
            return
        self.view.scroll_to(self.view.offset - direction * max(1., self.view.bounds.height-76))

    def handle_scroll(self, dy: float, x: float | None = None, y: float | None = None) -> None:
        if x is not None and y is not None and self.ui.scroll(x, self._canvas.height-y, dy):
            return
        self.view.scroll_to(self.view.offset - dy*self.view.step)

    def handle_click(self, x: float, y: float) -> bool:
        top = self._canvas.height-y
        if not self.ui.nodes[0].bounds.contains(x, top):
            self.hide()
        else:
            self.ui.press(x, top)
        return not self.visible

    def handle_mouse_drag(self, x: float, y: float) -> None:
        self.ui.drag(x, self._canvas.height-y)
