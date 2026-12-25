"""不启动窗口，验证声明式组件树、布局扩展及输入分发。"""
from pathlib import Path
import tempfile
from unittest.mock import Mock

import pytest

from src.ui import (Box, Button, Container, Grid, Horizontal, Label, Layout,
                    MemoryRenderer, Rect, Stack, UIRuntime, Vertical)
from src.systems.files import ResourceFiles

FRAME = Rect(0, 0, 640, 360)


def test_nested_layout_uses_top_left_and_excludes_hidden():
    ui = UIRuntime(MemoryRenderer())
    tree = ui.build({
        "type": "Container",
        "children": [{
            "type": "Panel", "style": {"x": "10%", "y": 20, "width": "50%"},
            "layout": {"type": "Vertical", "gap": 5},
            "children": [
                {"type": "Button", "style": {"height": 40}},
                {"type": "Button", "style": {"height": 50}, "visible": False},
                {"type": "Label", "id": "last", "props": {"text": "测试"}, "style": {"height": 25}},
            ],
        }],
    })
    ui.show(tree, FRAME)
    assert ui.by_id["last"].bounds == Rect(64, 65, 320, 25)
    ui.relayout(Rect(0, 0, 800, 600))
    assert ui.by_id["last"].bounds == Rect(80, 65, 400, 25)


def test_builtin_layouts_are_pure():
    boxes = [Box(width="25%", height=20), Box(width=50, height=30)]
    assert Horizontal(5).calculate(FRAME, boxes)[1] == Rect(165, 0, 50, 30)
    assert Vertical(8).calculate(FRAME, boxes)[1] == Rect(0, 28, 50, 30)
    assert Stack().calculate(FRAME, boxes) == [FRAME, FRAME]
    assert Grid(2, 10).calculate(FRAME, boxes)[1] == Rect(325, 0, 315, 360)
    assert Grid(3).calculate(FRAME, []) == []
    with pytest.raises(ValueError):
        Grid(0)


def test_project_components_layout_and_registry_isolation():
    log = []

    class Custom(Button):
        def on_mount(self):
            log.append("mount")

        def on_unmount(self):
            log.append("unmount")

    class Inset(Layout):
        def calculate(self, bounds, children):
            return [Rect(15, 15, 100, 40) for _ in children]

    renderer = MemoryRenderer()
    ui = UIRuntime(renderer)
    ui.components.register("Custom", Custom)
    ui.layouts.register("Inset", Inset)
    ui.actions.register("play", lambda ev: log.append(ev.target.id))
    spec = {"type": "Container", "layout": {"type": "Inset"}, "children": [
        {"type": "Custom", "id": "play_button", "events": {"click": "play"},
         "children": [{"type": "Label", "props": {"text": "继续"}}]},
    ]}
    ui.show(ui.build(spec), FRAME)
    ui.activate(17, 17)
    assert log == ["mount", "play_button"]
    assert ui.by_id["play_button"].children[0].bounds == Rect(15, 15, 100, 40)
    ui.hide()
    assert log == ["mount", "play_button", "unmount"]
    assert not ui.by_id and not renderer.frames
    with pytest.raises(ValueError, match="未注册"):
        UIRuntime(renderer).build(spec)
    with pytest.raises(ValueError, match="重复注册"):
        ui.components.register("Custom", Custom)


def test_data_binding_and_style_inheritance():
    renderer = MemoryRenderer()
    ui = UIRuntime(renderer)
    tree = ui.build({
        "styles": {"base": {"size": 12, "height": 24},
                   "heading": {"extends": "base", "size": 18}},
        "root": {"type": Label, "style": "heading", "props": {"text": {"bind": "name"}}}
    }, name="原名")
    ui.show(tree, FRAME)
    assert renderer.frames[0][0].size == 18
    assert tree.bounds.height == 24
    previous = renderer.frames[0]
    ui.update(1)
    assert renderer.frames[0] is previous
    ui.set_value("name", "新名")
    ui.update(0)
    assert renderer.frames[0][0].text == "新名"


def test_keyboard_pointer_and_disabled_container():
    ui = UIRuntime(MemoryRenderer())
    first, top = Mock(), Mock()
    tree = ui.build({"type": Container, "layout": {"type": Stack}, "children": [
        {"type": Button, "events": {"click": first}},
        {"type": Container, "id": "overlay", "children": [
            {"type": Button, "events": {"click": top}}]},
    ]})
    ui.show(tree, FRAME)
    ui.activate()
    top.assert_not_called()
    ui.activate(1, 1)
    top.assert_called_once()
    ui.by_id["overlay"].enabled = False
    ui.relayout(FRAME)
    ui.step(1)
    ui.activate()
    first.assert_called_once()


def test_errors_identify_layout_and_child():
    with tempfile.TemporaryDirectory() as directory:
        Path(directory, "bad.json").write_text(
            '{"type":"Container","children":[{"type":"Unknown"}]}', encoding="utf8")
        ui = UIRuntime(MemoryRenderer(), ResourceFiles(directory))
        with pytest.raises(ValueError, match=r"bad.json.*children\[0\].*Unknown"):
            ui.load("bad.json")
        with pytest.raises(ValueError, match="循环"):
            ui.build({"styles":{"a":{"extends":"a"}}, "root":{"type":"Button", "style":"a"}})
        with pytest.raises(ValueError, match="重复组件"):
            ui.show(ui.build({"type":"Container", "children":[
                {"type":"Panel","id":"x"}, {"type":"Panel","id":"x"}]}), FRAME)
        assert not ui.nodes
        with pytest.raises(ValueError, match="click"):
            ui.build({"type":"Button", "events":{"click":"unregistered.click()"}})
