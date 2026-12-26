"""未指定项目布局时使用的对白和选项。"""

def default_dialogue() -> dict[str, object]:
    tools = [("save", "存档", 66), ("load", "读档", 142), ("auto", "自动", 797),
             ("history", "回看", 873), ("settings", "设置", 949), ("hide", "隐藏", 1025)]
    return {"type": "Panel", "style": {"x": 70, "y": 533, "width": 1140, "height": 158,
                                        "radius": 22, "background": "#FFFDFC"},
            "props": {"opacity": {"bind": "opacity"}},
            "children": [
                {"type": "Panel", "style": {"x": 30, "y": -22, "width": 184, "height": 44,
                                             "radius": 21, "background": "#E45285"},
                 "children": [{"type": "Label", "style": {"size": 16, "bold": True,
                                                         "foreground": "#FFFFFF"},
                               "props": {"text": {"bind": "speaker"}, "font": {"bind": "font"}}}]},
                {"type": "DialogueText", "id": "body",
                 "style": {"x": 48, "y": 38, "width": 1044, "height": 76},
                 "props": {"text": {"bind": "text"}, "font": {"bind": "font"}, "size": {"bind": "size"}}},
                {"type": "Label", "style": {"x": 225, "y": 114, "width": 490, "height": 36, "size": 12},
                 "props": {"text": {"bind": "cue_label"}}},
                {"type": "AdvanceMark", "style": {"x": 1078, "y": 110, "width": 40, "height": 36},
                 "props": {"finished": {"bind": "finished"}}},
                *[{"type": "ToolButton", "style": {"x": x-33, "y": 114, "width": 66, "height": 36},
                   "props": {"text": {"bind": "auto_label"} if action == "auto" else title, "active": {"bind": "auto"} if action == "auto" else False},
                   "events": {"click": action}} for action, title, x in tools]]}


def default_choices() -> dict[str, object]:
    return {"type": "Repeater", "style": {"x": "25%", "width": "50%"},
            "layout": {"type": "Vertical", "center": True, "gap": 14},
            "props": {"items": {"bind": "choices"}, "template": {
                "type": "ChoiceButton", "style": {"height": 52},
                "props": {"text": {"bind": "text"}, "index": {"bind": "index"},
                          "font": {"bind": "font"}, "size": {"bind": "size"}},
                "events": {"click": "select"}}}}
