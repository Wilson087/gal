"""未提供项目音乐布局时使用的独立字典。"""


def default_music() -> dict[str, object]:
    controls = [("previous", "上一首"), ("play", {"bind": "play"}), ("next", "下一首"),
                ("stop", "停止"), ("loop", {"bind": "loop"})]
    return {"type": "Panel", "style": {"x": 140, "y": 50, "width": 1000, "height": 620,
                                        "radius": 28},
            "children": [
                {"type": "Label", "style": {"height": 84, "size": 22, "foreground": "#E45285"},
                 "props": {"text": "音乐鉴赏"}},
                {"type": "VirtualList", "id": "tracks",
                 "style": {"x": 60, "y": 86, "width": 880, "height": 256},
                 "props": {"items": {"bind": "tracks"}, "row_height": 64, "step": 64,
                           "template": {"type": "TrackButton", "enabled": {"bind": "unlocked"},
                                        "props": {"text": {"bind": "name"}, "number": {"bind": "number"},
                                                  "status": {"bind": "status"}},
                                        "events": {"click": "select"}}},
                 "children": [{"type": "ScrollBar"}]},
                {"type": "Label", "style": {"x": 60, "y": 356, "width": 360, "height": 40, "bold": True},
                 "props": {"text": {"bind": "title"}}},
                {"type": "Label", "style": {"x": 420, "y": 356, "width": 520, "height": 40, "size": 13},
                 "props": {"text": {"bind": "hint"}}},
                {"type": "SeekBar", "id": "seek", "enabled": {"bind": "seekable"},
                 "style": {"x": 150, "y": 406, "width": 700, "height": 32},
                 "props": {"value": {"bind": "progress"}}},
                *[{"type": "Label", "style": {"x": x, "y": 406, "width": 120, "height": 32, "size": 13},
                   "props": {"text": {"bind": name}}} for name, x in (("position", 30), ("duration", 850))],
                *[{"type": "Button", "id": name, "style": {"x": 80+i*170, "y": 460, "width": 160,
                   "height": 46, "background": "#149BAF", "foreground": "#FFFFFF", "radius": 16},
                   "props": {"text": caption}, "enabled": {"bind": "available"}, "events": {"click": name}}
                  for i, (name, caption) in enumerate(controls)],
                {"type": "Slider", "id": "volume", "style": {"x": 180, "y": 530, "width": 640, "height": 56},
                 "props": {"label": "音乐音量", "value": {"bind": "volume"}}, "events": {"change": "volume"}}]}
