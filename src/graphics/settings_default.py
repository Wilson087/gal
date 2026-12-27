"""没有指定项目布局时，为旧项目构建通用设置。"""
from systems.preferences import RANGES


def default_settings() -> dict[str, object]:
    def button(name: str, text: object, x: int, y: int = 649) -> dict[str, object]:
        return {"type": "Button", "id": "return_title" if name == "title" else name,
                "style": {"extends": "button", "x": x, "y": y},
                "props": {"text": text}, "events": {"click": name}}

    def page(title: str, english: str, children: list[dict[str, object]]) -> dict[str, object]:
        return {"type": "SettingsPage", "style": "content", "children": children,
                "props": {"title": title, "english": english, "help": title + "设置"}}

    def slider(name: str, title: str, row: int, unit: str = "%") -> dict[str, object]:
        props: dict[str, object] = {"label": title, "value": {"bind": name}, "unit": unit}
        if name in RANGES:
            props["limits"] = {"bind": "limits." + name}
        return {"type": "Slider", "id": name, "props": props,
                "style": {"y": 128 + row * 74, "height": 50},
                "events": {"change": "preference"}}

    labels = {"save": "覆盖存档", "load": "游戏中读取存档", "quick_save": "快速保存",
              "quick_load": "快速读取", "title": "返回标题", "quit": "退出游戏", "reset": "恢复默认设置"}
    switches: list[dict[str, object]] = [
        {"type": "Toggle", "id": "confirm." + key,
         "props": {"label": text, "value": {"bind": "confirm." + key}},
         "style": {"x": 8+i%3*342, "y": 106+i//3*112, "width": 213, "height": 71},
         "events": {"change": "preference"}} for i, (key, text) in enumerate(labels.items())]

    return {"styles": {
        "button": {"width": 147, "height": 44, "background": "#149BAF", "foreground": "#FFFFFF",
                   "size": 13, "bold": True, "radius": 10},
        "content": {"x": 165, "y": 154, "width": 937, "height": 474},
    }, "root": {"type": "Panel", "style": {"x": 8, "y": 8, "width": 1264, "height": 704,
                                               "background": "#FFFDFC"}, "children": [
        {"type": "Panel", "style": {"x": -8, "y": -8, "width": 1280, "height": 720, "background": "#FFFDFC"}},
        {"type": "Label", "style": {"width": 290, "height": 70, "size": 23, "bold": True},
         "props": {"text": "系统设置"}},
        {"type": "Label", "id": "help", "style": {"x": 310, "width": 770, "height": 70, "size": 12},
         "props": {"text": {"bind": "help"}}},
        {"type": "TabStrip", "style": {"x": 186, "y": 82, "width": 1052, "height": 62}},
        page("显示", "DISPLAY", [slider("overlay", "菜单遮罩", 0),
                                 button("fullscreen", {"bind": "fullscreen"}, 237, 211)]),
        page("程序", "PROGRAM", [slider("skip_rate", "快进速度", 0, "句/秒"),
            {"type": "Toggle", "id": "read_only_skip", "style": {"y": 224, "width": 260, "height": 72},
             "props": {"label": "仅跳已读", "value": {"bind": "read_only_skip"}}, "events": {"change": "preference"}}]),
        page("文本", "TEXT", [slider("speed", "文本速度", 0, ""), slider("delay", "自动等待", 1, "秒"),
                              slider("opacity", "对话框不透明度", 2),
                              {"type":"DialoguePreview", "style":{"y":346, "height":109},
                               "props":{"speaker":{"bind":"speaker"}, "text":{"bind":"preview"},
                                        "opacity":{"bind":"opacity"}}}]),
        page("声音", "SOUND", [slider("master","主音量",0), slider("bgm","背景音乐",1),
                               slider("voice","角色语音",2), slider("se","音效",3)]),
        page("确认", "DIALOG", switches),
        {"type": "SettingsPage", "props": {"title":"快捷键", "english":"SHORTCUT",
          "help":"将鼠标移到按键上查看功能。", "heading":False},
         "children": [{"type":"KeyboardDiagram", "style":{"x":-8,"y":174,"width":1280,"height":440},
                       "events":{"help":"help"}},
                      {"type":"Label", "style":{"x":38,"y":568,"width":430,"height":28,"align":"left","size":12},
                       "props":{"text":"Shift + F2    快速保存      Shift + F3    快速读取"}},
                      {"type":"Label", "style":{"x":38,"y":596,"width":350,"height":26,"align":"left","size":11},
                       "props":{"text":"Alt + Enter    切换全屏"}}]},
        button("title", "返回标题", 616), button("back", {"bind": "back"}, 776),
        button("reset", "恢复默认", 936), button("quit", "退出游戏", 1096),
    ]}}
