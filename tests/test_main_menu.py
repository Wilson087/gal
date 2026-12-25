"""
MainMenu 单元测试
=================
纯状态逻辑测试，pyglet 对象通过 _mocks.py mock。
"""

from __future__ import annotations

import sys
import unittest
from unittest.mock import MagicMock

import tests._mocks  # noqa: F401 — pyglet mock setup

from src.graphics.main_menu import MainMenu
from src.project import Project
from systems.files import ResourceFiles
from ui import load_extension
from pathlib import Path


class TestMainMenu(unittest.TestCase):
    """MainMenu 显示/隐藏/点击/键盘导航测试。"""

    def setUp(self) -> None:
        """每个测试前重置 mock 状态。"""
        for mod_name in ("pyglet.text", "pyglet.shapes", "pyglet.window"):
            mock_mod = sys.modules.get(mod_name)
            if mock_mod is not None:
                mock_mod.reset_mock()
        # Rectangle 返回带数值属性的 mock（hit-test 需要 <= 比较）
        shapes_mod = sys.modules["pyglet.shapes"]

        def _make_mock_shape(*args: object, **kwargs: object) -> MagicMock:
            m = MagicMock()
            for attr in ("x", "y", "width", "height"):
                if attr in kwargs:
                    setattr(m, attr, kwargs[attr])
                else:
                    setattr(m, attr, 0)
            return m

        shapes_mod.Rectangle.side_effect = _make_mock_shape
        shapes_mod.RoundedRectangle.side_effect = _make_mock_shape
        text_mod = sys.modules["pyglet.text"]
        text_mod.Label.return_value = MagicMock()
        pyg = sys.modules["pyglet"]
        pyg.text = sys.modules["pyglet.text"]
        pyg.shapes = sys.modules["pyglet.shapes"]
        pyg.window = sys.modules["pyglet.window"]

        # 设置键盘常量（MainMenu.handle_key 内部会 import pyglet.window）
        km = sys.modules["pyglet.window"].key
        km.UP = 0xFF52
        km.DOWN = 0xFF54
        km.ENTER = 0xFF0D
        km.SPACE = 0x20

    def _make_menu(self, bus=None) -> MainMenu:
        project = Project.load(Path("."))
        resources = MagicMock()
        resources.read_json.side_effect = ResourceFiles(project.resources).read_json
        menu = MainMenu(MagicMock(), MagicMock(), 1280, 720, resources, bus,
                        layout=project.title_layout, register=load_extension(project.ui_module))
        self.addCleanup(menu.hide)
        return menu

    def _buttons(self, menu):
        return menu.ui.by_id["actions"].children

    def _selected(self, menu):
        return -1 if menu.ui.focus is None else self._buttons(menu).index(menu.ui.focus)

    def test_plain_dict_fallback_and_custom_json(self) -> None:
        plain = MainMenu(MagicMock(), MagicMock(), 1280, 720)
        plain.show()
        self.addCleanup(plain.hide)
        self.assertIsNotNone(plain.ui.by_id["notice"])
        resources = MagicMock()
        resources.read_json.return_value = {
            "type": "Container", "layout": {"type": "Grid", "columns": 2},
            "children": [
                {"type": "Button", "props": {"text": "设置"}, "events": {"click": "settings"}},
                {"type": "Button", "props": {"text": "开始"}, "events": {"click": "new_game"}},
            ],
        }
        bus = MagicMock()
        custom = MainMenu(MagicMock(), MagicMock(), 1280, 720, resources, bus,
                          layout="ui/alternative.json")
        custom.show()
        self.addCleanup(custom.hide)
        custom.handle_click(800, 350)
        bus.emit.assert_called_once_with("menu_select", tag="new_game", index=1)
        resources.read_json.assert_called_once_with("ui/alternative.json")

    def test_show_hide(self) -> None:
        menu = self._make_menu()
        menu.show()
        self.assertTrue(menu.visible)
        menu.hide()
        self.assertFalse(menu.visible)

    def test_no_default_focus_on_open_leave_or_return(self) -> None:
        bus = MagicMock()
        menu = self._make_menu(bus)
        for _ in range(2):
            menu.show()
            menu.update(1)
            self.assertEqual(self._selected(menu), -1)
            self.assertTrue(all(btn.hover == 0 for btn in self._buttons(menu)))
            menu.handle_key(0xFF0D)
            menu.handle_key(0x20)
            bus.emit.assert_not_called()
            menu.handle_mouse_motion(200, 465)
            menu.update(.5)
            self.assertEqual(self._buttons(menu)[0].hover, 1)
            menu.handle_mouse_motion(700, 465)
            menu.update(.5)
            self.assertEqual(self._selected(menu), -1)
            self.assertEqual(self._buttons(menu)[0].hover, 0)
            menu.handle_key(0xFF54)
            self.assertEqual(self._selected(menu), 0)
            menu.hide()

    def test_click_selects(self) -> None:
        bus = MagicMock()
        menu = self._make_menu(bus)
        menu.show()
        # 点击第一个按钮
        btn = self._buttons(menu)[0]
        rect = btn.bounds
        cx = rect.x + rect.width / 2
        cy = 720 - (rect.y + rect.height / 2)
        menu.handle_click(cx, cy)
        bus.emit.assert_called_once_with("menu_select", tag="new_game", index=0)

    def test_hover_highlight(self) -> None:
        menu = self._make_menu()
        menu.show()

        # 悬停在第一个按钮
        btn = self._buttons(menu)[0]
        rect = btn.bounds
        cx = rect.x + rect.width / 2
        cy = 720 - (rect.y + rect.height / 2)
        menu.handle_mouse_motion(cx, cy)
        self.assertIs(menu.ui.hover, btn)

        # 移开
        menu.handle_mouse_motion(9999, 9999)
        self.assertIsNone(menu.ui.hover)

    def test_pointer_crossing_gaps_does_not_flash_start(self) -> None:
        bus = MagicMock()
        menu = self._make_menu(bus)
        menu.show()
        menu.update(1)
        for i in (4, 5, 6, 5, 4):
            r = self._buttons(menu)[i].bounds
            menu.handle_mouse_motion(260, 720 - r.y - 20)
            menu.update(.5)
            menu.handle_mouse_motion(260, 720 - r.y + 4)
            menu.handle_click(260, 720 - r.y + 4)
            menu.update(.1)
            self.assertEqual(self._buttons(menu)[0].hover, 0)
            self.assertEqual(self._buttons(menu)[i].hover, 1)
        bus.emit.assert_not_called()
        menu.handle_key(0xFF54)
        self.assertEqual(self._selected(menu), 5)

    def test_hover_motion_does_not_move_hit_area(self) -> None:
        bus = MagicMock()
        menu = self._make_menu(bus)
        menu.show()
        menu.update(1)
        rect = self._buttons(menu)[5].bounds
        x = rect.x + 2
        for frame in range(40):
            menu.handle_mouse_motion(x, 720 - rect.y - 20 + frame % 2)
            menu.update(1 / 60)
            self.assertIs(menu.ui.hover, menu.ui.by_id["settings"])
        self.assertGreater(next(iter(menu.ui.by_id["settings"].draw())).rect.x, x)
        menu.handle_click(x, 720 - rect.y - 20)
        bus.emit.assert_called_once_with("menu_select", tag="settings", index=5)

    def test_key_navigation(self) -> None:
        menu = self._make_menu()
        menu.show()

        # 按上（不应小于 0）
        menu.handle_key(0xFF52)  # UP
        self.assertEqual(self._selected(menu), 0)

        # 按下
        menu.handle_key(0xFF54)  # DOWN
        self.assertEqual(self._selected(menu), 1)

        # 再按下
        menu.handle_key(0xFF54)  # DOWN
        self.assertEqual(self._selected(menu), 2)

        # 按上
        menu.handle_key(0xFF52)  # UP
        self.assertEqual(self._selected(menu), 1)

    def test_key_select_last_item(self) -> None:
        menu = self._make_menu()
        menu.show()

        # 一直按到末尾
        for _ in range(10):
            menu.handle_key(0xFF54)  # DOWN
        self.assertEqual(self._selected(menu), 6)  # 共 7 项 (0-6)

    def test_overlay_opacity(self) -> None:
        menu = self._make_menu()
        menu.show()
        menu.set_overlay_opacity(0.5)
        mist = next(node for node in menu.ui.nodes if "opacity" in node.bindings)
        self.assertEqual(next(iter(mist.draw())).opacity, 127)
