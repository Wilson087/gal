"""项目没有提供存读档或弹窗布局时使用的内置组件树。"""

type Spec = dict[str, object]


def _label(name: str, x: int, y: int, width: int, size: int = 13) -> Spec:
    return {"type": "Label", "props": {"text": {"bind": name}},
            "style": {"x": x, "y": y, "width": width, "height": 36, "size": size}}


def _button(action: str, text: object, x: int, y: int, width: int,
            visible: str = "") -> Spec:
    item: Spec = {"type": "Button", "props": {"text": text}, "events": {"click": action},
                  "style": {"x": x, "y": y, "width": width, "height": 46, "radius": 14,
                            "size": 13, "background": "#149BAF", "foreground": "#FFFFFF"}}
    if visible:
        item["visible"] = {"bind": visible}
    return item


def _panel(children: list[Spec]) -> Spec:
    return {"type": "Panel", "style": {"background": "#314667", "opacity": 152},
            "children": [{"type": "Panel", "style": {"x": 165, "y": 89, "width": 950,
                                                      "height": 542, "radius": 28},
                          "children": [_label("title", 0, 42, 950, 20), *children]}]}


def default_slots() -> Spec:
    card = {"type": "Button", "style": {"background": "#E7F3F7", "highlight": "#FFD2E1", "radius": 16},
            "events": {"click": "choose"}, "children": [
                _label("number", 10, 13, 60), _label("time", 70, 13, 240),
                _label("preview", 16, 50, 388),
                {"type": "DeleteButton", "visible": {"bind": "occupied"},
                 "style": {"x": 333, "y": 14, "width": 70, "height": 34, "radius": 15,
                           "background": "#FFE3EB", "foreground": "#A7264E", "size": 12},
                 "props": {"text": "删除"}, "events": {"click": "delete"}}]}
    return _panel([
        {"type": "SlotGrid", "props": {"card": card},
         "style": {"x": 45, "y": 121, "width": 860, "height": 336},
         "layout": {"type": "Grid", "columns": 2, "gap": 18}},
        _label("page", 750, 42, 135), _label("message", 160, 474, 630),
        _button("previous", "上一页", 45, 466, 108), _button("next", "下一页", 797, 466, 108)])


def default_confirm() -> Spec:
    return _panel([
        _label("question", 0, 155, 950, 19), _label("info", 0, 218, 950),
        _label("warning", 0, 261, 950),
        _button("back", "取消", 256, 315, 195, "prompt"),
        _button("accept", {"bind": "caption"}, 499, 315, 195, "prompt"),
        _button("back", "关闭", 378, 315, 195, "about")])
