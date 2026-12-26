"""通用滚动容器与模板复用，仅使用内存渲染器。"""
import pytest

from src.ui import MemoryRenderer, Rect, UIRuntime, VirtualList


def test_scroll_view_clips_paint_and_hits_with_nested_content():
    renderer = MemoryRenderer()
    ui = UIRuntime(renderer)
    seen = []
    ui.actions.register("pick", lambda event: seen.append(event.target.id))
    root = ui.build({"type": "ScrollView", "props": {"step": 30},
                     "children": [{"type": "ScrollView", "id": "inner",
                                   "style": {"y": 30, "height": 100},
                                   "props": {"step": 50},
                                   "children": [{"type": "Button", "id": "wide",
                                                 "style": {"height": 150},
                                                 "events": {"click": "pick"}}]}]})
    ui.show(root, Rect(10, 10, 200, 100))
    assert renderer.clips[2] == Rect(10, 40, 200, 70)
    assert not ui.activate(20, 115)
    assert ui.activate(20, 90)
    assert seen == ["wide"]
    assert ui.scroll(20, 90, -1)
    assert ui.by_id["inner"].offset == 50 and root.offset == 0
    assert not ui.activate(20, 18)
    assert ui.scroll(20, 90, -1)
    ui.update(0)
    assert root.offset == 30
    assert renderer.clips[2] == Rect(10, 10, 200, 100)
    assert not ui.scroll(20, 90, -1)
    assert not ui.scroll(9, 20, 1)
    ui.hide()
    assert not renderer.frames and not renderer.clips


def test_scrollbar_drag_capture_and_relayout():
    ui = UIRuntime(MemoryRenderer())
    root = ui.build({"type": "ScrollView", "layout": {"type": "Vertical"},
                     "children": [{"type": "Panel", "style": {"height": 200}},
                                  {"type": "Panel", "style": {"height": 200}},
                                  {"type": "ScrollBar", "id": "bar", "style": {"width": 20}}]})
    ui.show(root, Rect(0, 0, 200, 100))
    bar = ui.by_id["bar"]
    assert root.maximum == 300
    assert bar.thumb == Rect(180, 0, 20, 36)
    ui.press(190, 10)
    ui.drag(500, 42)
    assert ui.capture is bar and root.offset == 150
    assert bar.thumb.y == 32
    ui.drag(500, 500)
    assert root.offset == 300 and bar.pressed
    ui.cancel_drag()
    ui.drag(190, 0)
    assert not bar.pressed and root.offset == 300
    ui.press(190, 0)
    assert root.offset == 0
    ui.relayout(Rect(0, 0, 200, 450))
    assert ui.capture is None and root.maximum == 0
    ui.press(190, 0)
    assert ui.capture is None


def test_large_variable_list_reuses_rows_and_keeps_correct_actions():
    ui = UIRuntime(MemoryRenderer())
    clicked = []
    rows = [{"label": str(i), "height": 150 if i % 2 else 50, "active": bool(i % 2)}
            for i in range(10000)]
    tree = ui.build({"type": "VirtualList", "props": {
        "items": rows, "height_key": "height", "start_at_end": True, "template": {
            "type": "Button", "props": {"text": {"bind": "label"}}, "enabled": {"bind": "active"},
            "events": {"click": lambda event: clicked.append(tree.index_of(event.target))}}}})
    assert isinstance(tree, VirtualList)
    ui.show(tree, Rect(0, 0, 320, 200))
    assert tree.first == 9998 and len(tree.rows) == 2
    first = tree.rows[0]
    assert not ui.activate(50, 10)
    assert ui.activate(50, 60) and clicked == [9999]
    tree.scroll_to(75)
    ui.update(0)
    assert tree.first == 1 and len(tree.rows) == 3
    assert first is tree.rows[0] and first.text == "1"
    assert first.bounds == Rect(0, -25, 320, 150)
    assert not ui.activate(10, -5)
    assert ui.activate(10, 5) and clicked == [9999, 1]
    assert not ui.activate(10, 130)
    assert ui.activate(10, 190) and clicked[-1] == 3
    tree.scroll_to(0)
    ui.update(0)
    assert tree.first == 0 and len(ui.nodes) == 4
    assert not ui.activate(10, 1900)
    ui.relayout(Rect(0, 0, 320, 500))
    assert len(tree.rows) == 6
    assert tree.rows[5].text == "5"


def test_empty_list_and_invalid_row_height():
    ui = UIRuntime(MemoryRenderer())
    tree = ui.build({"type": "VirtualList", "props": {"items": [], "template": {"type": "Label"}}})
    ui.show(tree, Rect(0, 0, 100, 100))
    assert tree.maximum == 0 and not tree.rows
    assert not ui.scroll(10, 10, -5)
    with pytest.raises(ValueError, match="行高"):
        VirtualList([{}], {}, row_height=0)


def test_virtual_list_updates_visible_and_recycled_rows():
    ui = UIRuntime(MemoryRenderer())
    tree = ui.build({"type": "VirtualList", "props": {
        "items": [{"label": str(n)} for n in range(20)], "row_height": 40,
        "height_key": "height", "template": {"type": "Button", "props": {"text": {"bind": "label"}}}}})
    ui.show(tree, Rect(0, 0, 200, 80))
    tree.update_row(0, label="暂停")
    assert tree.rows[0].text == "暂停"
    tree.update_row(19, label="播放")
    tree.reveal(19)
    ui.update(0)
    assert tree.first == 18 and tree.rows[1].text == "播放"
    tree.reveal(0)
    ui.update(0)
    assert tree.first == 0 and tree.rows[0].text == "暂停"
    with pytest.raises(ValueError):
        tree.update_row(0, height=33)


def test_virtual_grid_reuses_cells_and_excludes_tail_padding():
    ui = UIRuntime(MemoryRenderer())
    grid = ui.build({"type": "VirtualGrid", "props": {
        "columns": 3, "gap": 10, "row_height": 100,
        "items": [{"src": f"{i}.png", "title": str(i)} for i in range(1000)],
        "template": {"type": "ImageButton", "props": {"text": {"bind": "title"}, "src": {"bind": "src"}}}
    }})
    ui.show(grid, Rect(0, 0, 620, 200))
    assert len(grid.rows) == 6
    assert grid.rows[2].bounds == Rect(420, 0, 200, 100)
    grid.reveal(999)
    ui.update(0)
    assert grid.first == 996 and grid.index_of(grid.rows[3]) == 999
    assert grid.rows[3].src == "999.png"
    ui.motion(340, 160)
    assert ui.focus is None
    grid.scroll_to(50)
    ui.update(0)
    assert len(grid.rows) == 9 and grid.rows[8].src == "8.png"
