"""不依赖项目扩展的鉴赏布局。"""
type Spec = dict[str, object]


def bind(name: str) -> dict[str, str]:
    return {"bind": name}


def node(kind: str, x: int, y: int, w: int, h: int, **values: object) -> Spec:
    return dict(type=kind, style=dict(x=x, y=y, width=w, height=h), **values)


def label(text: object, x: int, y: int, w: int, size: int = 14, fg: str = "#52728F") -> Spec:
    return node("Label", x, y, w, 46, props=dict(text=text, align="left", size=size,
                                                foreground=fg, bold=size >= 16))


def button(text: str, action: str, x: int, y: int, w: int) -> Spec:
    return node("Button", x, y, w, 44, id=action, events=dict(click=action),
                props=dict(text=text, background="#149BAF", foreground="#FFFFFF", size=13, radius=18))


def panel(children: list[Spec]) -> Spec:
    return node("Panel", 64, 36, 1152, 648, props=dict(background="#FFFDFC", radius=28),
                children=children)


def viewer() -> Spec:
    return dict(type="ImageViewer", id="viewer", props=dict(src=bind("image"), fade=.22))


def default_cg() -> Spec:
    grid = panel([
        label("CG 画廊   /   GALLERY", 48, 22, 600, 21, "#E45285"),
        label(bind("count"), 870, 24, 210),
        node("Panel", 48, 82, 1056, 3, props=dict(background="#A1D8DC")),
        node("VirtualGrid", 48, 104, 1056, 468, id="cards", props=dict(
            items=bind("items"), columns=3, gap=18, row_height=234, step=117,
            template=dict(type="ImageButton", enabled=bind("unlocked"),
                          props=dict(src=bind("thumb"), text=bind("caption")), events=dict(click="open"))),
             children=[{"type": "ScrollBar"}]),
        label(bind("hint"), 48, 578, 820, 12)])
    grid["visible"] = bind("grid")
    full = dict(type="Panel", visible=bind("full"), props=dict(background="#192337"), children=[
        dict(type="Container", props=dict(clip_children=True), children=[viewer()]),
        dict(type="Container", visible=bind("multiple"), children=[
            button("‹", "previous", 24, 338, 54), button("›", "next", 1202, 338, 54)]),
        node("Panel", 24, 652, 334, 44, props=dict(background="#192337", radius=18, opacity=195),
             children=[label(bind("title"), 22, 0, 300, 13, "#FFFFFF")]),
        button("适应窗口", "reset", 566, 652, 148)])
    return dict(type="Container", children=[grid, full])


def options(name: str, action: str, y: int, height: int) -> Spec:
    return node("VirtualList", 46, y, 336, height, id=name, props=dict(
        items=bind(name), row_height=56, step=56, template=dict(type="Container", children=[
            node("Button", 0, 4, 310, 48, events=dict(click=action),
                 props=dict(text=bind("label"), selected=bind("selected"), radius=16,
                            background="#EAF5F7", highlight="#149BAF", size=13))])),
        children=[{"type": "ScrollBar"}])


def default_characters() -> Spec:
    return panel([
        label("立绘鉴赏   /   CHARACTER", 46, 23, 560, 20, "#E45285"),
        node("Panel", 46, 82, 1058, 3, props=dict(background="#A1D8DC")),
        label("角色", 46, 96, 310, 16),
        options("characters", "character", 143, 112),
        label("立绘差分", 46, 268, 310, 16),
        options("variants", "variant", 315, 280),
        node("Panel", 404, 104, 702, 440, props=dict(background="#EBF6FA", radius=18)),
        node("Container", 404, 104, 702, 440, props=dict(clip_children=True), children=[viewer()]),
        label(bind("name"), 408, 550, 350, 16),
        label(bind("hint"), 408, 584, 440, 12),
        button("重置视图", "reset", 848, 568, 120),
        button("截图", "capture", 982, 568, 120)])
