"""
UI 模块单元测试
===============
测试 UIElement ABC + DialogBox / ChoiceMenu / BacklogViewer / SettingsPanel。
纯状态逻辑测试，不测试渲染。pyglet 对象通过 _mocks.py mock。
"""

from __future__ import annotations

import sys
import unittest
from unittest.mock import MagicMock, patch

import tests._mocks  # noqa: F401 — pyglet mock setup

from src.core.events import Event
from ui import MemoryRenderer
from src.graphics.ui import (
    UIElement,
    DialogBox,
    ChoiceMenu,
    BacklogViewer,
    SettingsPanel,
    UIManager,
)


def _make_mock_shape(*args: object, **kwargs: object) -> MagicMock:
    """创建带真实坐标属性的 mock 图形对象（用于 hit-test 运算）。"""
    m = MagicMock()
    for attr in ("x", "y", "width", "height"):
        if attr in kwargs:
            setattr(m, attr, kwargs[attr])
        else:
            setattr(m, attr, 0)
    return m


class TestUIElement(unittest.TestCase):
    """UIElement ABC 测试。"""

    def test_uielement_cannot_instantiate(self) -> None:
        """ABC 不能直接实例化。"""
        with self.assertRaises(TypeError):
            UIElement()  # type: ignore[abstract]

    def test_uielement_visible_default(self) -> None:
        """子类默认 visible=False。"""

        class _Concrete(UIElement):
            def show(self) -> None: self._visible = True
            def hide(self) -> None: self._visible = False
            def update(self, dt: float) -> None: pass
            def draw(self) -> None: pass

        obj = _Concrete()
        self.assertFalse(obj.visible)
        obj.show()
        self.assertTrue(obj.visible)
        obj.hide()
        self.assertFalse(obj.visible)


class _UIBase(unittest.TestCase):
    """UI 测试基类 —— 提供 mock 对象创建和 mock 重置。"""

    def setUp(self) -> None:
        # 独立测组件树，真实渲染由窗口测试覆盖。
        for module in ("settings", "dialogue"):
            backend = patch(f"src.graphics.{module}.PygletRenderer", side_effect=lambda *args: MemoryRenderer())
            backend.start()
            self.addCleanup(backend.stop)
        for mod_name in ("pyglet.text", "pyglet.shapes", "pyglet.window"):
            mock_mod = sys.modules.get(mod_name)
            if mock_mod is not None:
                mock_mod.reset_mock()
        shapes_mod = sys.modules["pyglet.shapes"]
        shapes_mod.Rectangle.side_effect = _make_mock_shape
        shapes_mod.RoundedRectangle.side_effect = _make_mock_shape
        text_mod = sys.modules["pyglet.text"]
        text_mod.Label.return_value = MagicMock()
        pyg = sys.modules["pyglet"]
        pyg.text = sys.modules["pyglet.text"]
        pyg.shapes = sys.modules["pyglet.shapes"]
        pyg.window = sys.modules["pyglet.window"]

    @property
    def _mock_batch(self) -> MagicMock:
        return MagicMock()

    @property
    def _mock_group(self) -> MagicMock:
        return MagicMock()

    @property
    def _mock_event_bus(self) -> MagicMock:
        return MagicMock()

    @property
    def _mock_window(self) -> MagicMock:
        w = MagicMock()
        w.fullscreen = False
        return w

    @property
    def _mock_audio(self) -> MagicMock:
        a = MagicMock()
        a._volumes = {"bgm": 0.8, "voice": 1.0, "se": 0.6}
        return a


# ── 2. DialogBox ──────────────────────────────────────────────

class TestPortraitViewer(_UIBase):
    def test_switch_preserves_sprite_while_rebuilding_controls(self) -> None:
        from src.graphics.gallery import CharacterViewer
        from systems.files import ResourceFiles
        resources = MagicMock()
        resources.read_json.side_effect = ResourceFiles("resources").read_json
        resources.get_image.return_value = MagicMock(width=1024, height=1536)
        viewer = CharacterViewer(self._mock_batch, self._mock_group, 1280, 720,
                                 resources, "resources/data/characters.json")
        viewer.load_config()
        viewer.show()
        for char_id in ("sora", "mio"):
            row = viewer.listing("characters").rows[list(viewer._characters).index(char_id)]
            rect = row.bounds
            viewer.handle_click(rect.x + 40, 720-rect.y-25)
            self.assertEqual(viewer._current_char, char_id)
            for i, (_, path) in enumerate(viewer._variants[char_id]):
                viewer.select_variant(i)
                self.assertEqual(viewer.ui.by_id["viewer"].paths, (path,))
        viewer.hide()
        self.assertFalse(viewer.ui.nodes)

class TestDialogBox(_UIBase):
    """DialogBox 打字机效果、点击推进、历史记录测试。"""

    def test_dialog_show_text_state(self) -> None:
        box = DialogBox(self._mock_batch, self._mock_group, 1280, 720, event_bus=self._mock_event_bus)
        box.show_text("Rei", "前辈，早上好～")
        self.assertEqual(box._full_text, "前辈，早上好～")
        self.assertEqual(box._current_speaker, "Rei")
        self.assertEqual(box._visible_chars, 0)
        self.assertFalse(box._finished)
        self.assertTrue(box.visible)

    def test_dialog_typewriter_advance(self) -> None:
        box = DialogBox(
            self._mock_batch, self._mock_group, 1280, 720,
            chars_per_second=10.0, event_bus=self._mock_event_bus,
        )
        box.show_text("", "0123456789")  # 10 chars
        box.update(0.5)  # 5 chars
        self.assertEqual(box._visible_chars, 5)
        self.assertFalse(box._finished)

    def test_slow_text_preserves_fractional_frames(self) -> None:
        box = DialogBox(self._mock_batch, self._mock_group, 1280, 720, chars_per_second=10)
        box.show_text("", "0123456789")
        for _ in range(30):
            box.update(1 / 60)
        self.assertEqual(box._visible_chars, 5)

    def test_dialog_typewriter_completes(self) -> None:
        bus = self._mock_event_bus
        box = DialogBox(
            self._mock_batch, self._mock_group, 1280, 720,
            chars_per_second=10.0, event_bus=bus,
        )
        box.show_text("", "01234")  # 5 chars
        box.update(1.0)  # 10 chars — exceeds
        self.assertTrue(box._finished)
        bus.emit.assert_called_with(Event.DIALOGUE_COMPLETE)

    def test_dialog_finish(self) -> None:
        box = DialogBox(self._mock_batch, self._mock_group, 1280, 720, event_bus=self._mock_event_bus)
        box.show_text("Rei", "你好世界")
        box.finish()
        self.assertEqual(box._visible_chars, 4)
        self.assertTrue(box._finished)
        self.assertTrue(box.is_finished())

    def test_dialog_is_finished(self) -> None:
        box = DialogBox(
            self._mock_batch, self._mock_group, 1280, 720,
            chars_per_second=1.0, event_bus=self._mock_event_bus,
        )
        box.show_text("", "很长的文本")
        self.assertFalse(box.is_finished())
        box.finish()
        self.assertTrue(box.is_finished())

    def test_dialog_click_finished_emits_next(self) -> None:
        bus = self._mock_event_bus
        box = DialogBox(self._mock_batch, self._mock_group, 1280, 720, event_bus=bus)
        box.show_text("Rei", "你好")
        box.finish()  # 先完成打字
        bus.emit.reset_mock()
        box.handle_click(640, 100)
        bus.emit.assert_called_with(Event.DIALOGUE_NEXT)

    def test_dialog_click_unfinished_finishes(self) -> None:
        bus = self._mock_event_bus
        box = DialogBox(self._mock_batch, self._mock_group, 1280, 720, event_bus=bus)
        box.show_text("Rei", "你好")
        self.assertFalse(box._finished)
        box.handle_click(640, 100)
        # 应变为已完成
        self.assertTrue(box._finished)
        # 不应 emit DIALOGUE_NEXT（只是 finish，不推进）
        calls = [c[0][0] for c in bus.emit.call_args_list if c[0]]
        self.assertNotIn(Event.DIALOGUE_NEXT, calls)

    def test_dialog_history_accumulates(self) -> None:
        box = DialogBox(self._mock_batch, self._mock_group, 1280, 720, event_bus=self._mock_event_bus)
        box.show_text("A", "第一句")
        box.show_text("B", "第二句")
        box.show_text("C", "第三句")
        hist = box.get_history()
        self.assertEqual(len(hist), 2)  # 前两句已保存，第三句还在显示中
        self.assertEqual(hist[0], {"speaker": "A", "text": "第一句"})
        self.assertEqual(hist[1], {"speaker": "B", "text": "第二句"})

    def test_pages_keep_one_history_entry_and_restore_position(self):
        bus = self._mock_event_bus
        box = DialogBox(self._mock_batch, self._mock_group, 1280, 720, event_bus=bus)
        text = "一" * 82 + "最后一页"
        box.show_text("澪", text, "voice01")
        box.finish()
        self.assertFalse(box.is_finished())
        self.assertEqual(box.ui.by_id["body"].text, "一" * 82)
        box.handle_click(0, 0)
        box.update(1/30)
        box.conceal()
        box.show()
        self.assertEqual(box.voice, "voice01")
        self.assertEqual(box.ui.by_id["body"].text, "最后")
        box.finish()
        self.assertTrue(box.is_finished())
        bus.emit.assert_not_called()
        box.handle_click(0, 0)
        bus.emit.assert_called_once_with(Event.DIALOGUE_NEXT)
        root = box.ui.nodes[0]
        box.show_text("", "下一句")
        self.assertIs(box.ui.nodes[0], root)
        self.assertEqual(box.get_history(), [{"speaker": "澪", "text": text}])

    def test_auto_reads_every_page_before_advancing(self):
        bus = self._mock_event_bus
        box = DialogBox(self._mock_batch, self._mock_group, 1280, 720, event_bus=bus)
        box.show_text("", "第一行\n第二行\n第三行")
        box.toggle_auto()
        box.update(1)
        box.update(5)
        bus.emit.assert_not_called()
        box.update(1)
        bus.emit.assert_called_once_with(Event.DIALOGUE_COMPLETE)
        box.update(5)
        bus.emit.assert_called_with(Event.DIALOGUE_NEXT)

    def test_read_only_mode_roundtrip_and_reset(self):
        from systems.preferences import Preferences
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            path = Path(directory)/"preferences.json"
            panel = SettingsPanel(self._mock_batch, self._mock_group, 1280, 720)
            panel.apply_preferences(Preferences(path))
            panel.show()
            panel.select_page(1)
            switch = panel.ui.by_id["read_only_skip"]
            b = switch.bounds
            panel.handle_click(b.x+10, 720-b.y-b.height+15)
            panel.hide()
            self.assertTrue(Preferences(path).read_only_skip)
            panel.reset_defaults()
            self.assertFalse(Preferences(path).read_only_skip)

    def test_page_marks_skip_and_automatic_wait(self):
        box = DialogBox(self._mock_batch, self._mock_group, 1280, 720, chars_per_second=10)
        log = []
        box.on_mark = lambda *args: log.append(args) or .5
        read = []
        box.on_read = lambda: read.append(True)
        box.show_text("", "字"*82+"第二页", marks=((2,"a"),(70,"b"),(84,"c")))
        box.update(.2)
        self.assertEqual(log, [("a",False,False)])
        box.finish()
        self.assertEqual(log[-1], ("b",True,False))
        self.assertFalse(read)
        box.handle_click(0,0)
        box.toggle_auto()
        box.update(.3)
        self.assertEqual(box._visible_chars, 2)
        self.assertEqual(log[-1], ("c",False,False))
        box.update(.2)
        self.assertEqual(box._auto_time, 0)
        box.update(1)
        self.assertEqual(read, [True])
        self.assertEqual(len(log), 3)

    def test_dialog_indicator_blink(self) -> None:
        box = DialogBox(self._mock_batch, self._mock_group, 1280, 720, event_bus=self._mock_event_bus)
        box.show_text("", "test")
        box.finish()
        mark = next(i for i, node in enumerate(box.ui.nodes) if "finished" in node.bindings)
        before = box.ui.renderer.frames[mark][0].opacity
        box.update(0.5)  # 0.5s 后应切换
        self.assertNotEqual(box.ui.renderer.frames[mark][0].opacity, before)
        box.update(0.5)  # 再 0.5s 后应切回
        self.assertEqual(box.ui.renderer.frames[mark][0].opacity, before)


# ── 3. ChoiceMenu ────────────────────────────────────────────

class TestChoiceMenu(_UIBase):
    """ChoiceMenu 选项列表、键盘导航、点击测试。"""

    def test_choice_show_hide(self) -> None:
        menu = ChoiceMenu(self._mock_batch, self._mock_group, 1280, 720, event_bus=self._mock_event_bus)
        menu.show([("选项A", "tag_a"), ("选项B", "tag_b")])
        self.assertTrue(menu.visible)
        self.assertIsNone(menu.ui.focus)
        self.assertEqual(len(menu.ui.nodes[0].children), 2)
        menu.hide()
        self.assertFalse(menu.visible)
        self.assertEqual(len(menu.ui.nodes), 0)

    def test_choice_wrap_scroll_and_focus(self):
        menu = ChoiceMenu(self._mock_batch, self._mock_group, 1280, 720)
        long = "如果我不把声音传回学校，而是留在候船亭里，等最后一班船出发以后再把这段录音交给她。"
        menu.show([(long, 1), ("把耳机交给她。", 2)]*7)
        for i in range(14):
            menu.handle_key(1)
            button = menu.ui.focus
            self.assertIs(button, button.parent.children[i])
            self.assertEqual(button.size, 20)
            self.assertGreaterEqual(button.bounds.y, 48)
            self.assertLessEqual(button.bounds.y + button.bounds.height, 484)
            self.assertEqual(len(button.lines), 1 if i%2 else 2)

    def test_choice_keyboard_nav(self) -> None:
        menu = ChoiceMenu(self._mock_batch, self._mock_group, 1280, 720, event_bus=self._mock_event_bus)
        menu.show([("A", 1), ("B", 2), ("C", 3)])
        menu.handle_key(1)  # 下
        self.assertIs(menu.ui.focus, menu.ui.nodes[0].children[0])
        menu.handle_key(1)  # 下
        self.assertIs(menu.ui.focus, menu.ui.nodes[0].children[1])

    def test_choice_keyboard_clamp(self) -> None:
        menu = ChoiceMenu(self._mock_batch, self._mock_group, 1280, 720, event_bus=self._mock_event_bus)
        menu.show([("A", 1)])
        menu.handle_key(-1)  # 上（应 clamp 到 0）
        self.assertIs(menu.ui.focus, menu.ui.nodes[0].children[0])
        menu.handle_key(1)  # 下（应 clamp 到 0）
        self.assertIs(menu.ui.focus, menu.ui.nodes[0].children[0])

    def test_choice_enter_requires_focus_and_resets_between_branches(self):
        bus = self._mock_event_bus
        menu = ChoiceMenu(self._mock_batch, self._mock_group, 1280, 720, event_bus=bus)
        menu.show([("A", 17), ("B", 23)])
        menu.handle_key(0)
        bus.emit.assert_not_called()
        menu.handle_key(1)
        menu.handle_key(0)
        bus.emit.assert_called_once_with("choice_selected", index=1, tag=23)
        menu.show()
        self.assertIsNone(menu.ui.focus)

    def test_choice_click_hit(self) -> None:
        bus = self._mock_event_bus
        menu = ChoiceMenu(self._mock_batch, self._mock_group, 1280, 720, event_bus=bus)
        menu.show([("A", "tag_a"), ("B", "tag_b")])

        # 点击第一个按钮的中心
        first = menu.ui.nodes[0].children[0]
        rect = first.bounds
        cx = rect.x + rect.width / 2
        cy = 720 - rect.y - rect.height / 2
        menu.handle_click(cx, cy)

        # 应发出选择事件
        bus.emit.assert_called_with("choice_selected", index=0, tag="tag_a")
        self.assertFalse(menu.visible)  # 选中后自动隐藏

    def test_choice_click_miss(self) -> None:
        bus = self._mock_event_bus
        menu = ChoiceMenu(self._mock_batch, self._mock_group, 1280, 720, event_bus=bus)
        menu.show([("A", 1)])
        # 点击远离按钮的位置
        menu.handle_click(9999, 9999)
        # 不应 emit choice_selected
        for call in bus.emit.call_args_list:
            args = call[0]
            if args and args[0] == "choice_selected":
                self.fail("不应发出 choice_selected")
        self.assertTrue(menu.visible)  # 未命中不应隐藏

    def test_choice_mouse_hover(self) -> None:
        menu = ChoiceMenu(self._mock_batch, self._mock_group, 1280, 720, event_bus=self._mock_event_bus)
        menu.show([("A", 1), ("B", 2)])
        # 悬停在第一个按钮上
        first = menu.ui.nodes[0].children[0]
        rect = first.bounds
        cx = rect.x + rect.width / 2
        cy = 720 - rect.y - rect.height / 2
        menu.handle_mouse_motion(cx, cy)
        self.assertIs(menu.ui.hover, first)

        # 移开
        menu.handle_mouse_motion(9999, 9999)
        self.assertIsNone(menu.ui.hover)


# ── 4. BacklogViewer ─────────────────────────────────────────

class TestBacklogViewer(_UIBase):
    """BacklogViewer 显示/隐藏/滚动/点击测试。"""

    def test_backlog_show_hide(self) -> None:
        viewer = BacklogViewer(self._mock_batch, self._mock_group, 1280, 720)
        viewer.show([{"speaker": "Rei", "text": "你好"}])
        self.assertTrue(viewer.visible)
        viewer.hide()
        self.assertFalse(viewer.visible)

    def test_rewind_default_layout(self):
        viewer = BacklogViewer(self._mock_batch, self._mock_group, 1280, 720)
        viewer.can_rewind = lambda i: i == 1
        called = []
        viewer.on_rewind = called.append
        viewer.show([{"speaker": "穹", "text": "选吧。"}, {"kind": "choice", "text": "一起写节目单"}])
        viewer.locate(-1)
        self.assertFalse(called)
        button = viewer.view.rows[1].children[-1]
        b = button.bounds
        viewer.handle_click(b.x+10, 720-b.y-10)
        self.assertEqual(called, [1])
        viewer.hide()

    def test_backlog_scroll_clamp(self) -> None:
        viewer = BacklogViewer(self._mock_batch, self._mock_group, 1280, 720)
        viewer.show([{"speaker": "A", "text": "短"}])
        # 只有一条记录，max_scroll 应为 0
        viewer.handle_scroll(-5)  # 向下滚
        self.assertEqual(viewer.view.offset, 0.0)
        viewer.handle_scroll(5)  # 向上滚
        self.assertEqual(viewer.view.offset, 0.0)

    def test_backlog_click_outside(self) -> None:
        viewer = BacklogViewer(self._mock_batch, self._mock_group, 1280, 720)
        viewer.show([{"speaker": "A", "text": "test"}])
        # 点击左上角（内容区域外）
        result = viewer.handle_click(5, 5)
        self.assertTrue(result)
        self.assertFalse(viewer.visible)

    def test_backlog_click_inside(self) -> None:
        viewer = BacklogViewer(self._mock_batch, self._mock_group, 1280, 720)
        viewer.show([{"speaker": "A", "text": "test"}])
        # 点击内容区域中心
        cx = viewer.view.bounds.x + viewer.view.bounds.width/2
        cy = 720 - viewer.view.bounds.y - viewer.view.bounds.height/2
        result = viewer.handle_click(cx, cy)
        self.assertFalse(result)
        self.assertTrue(viewer.visible)  # 不关闭


# ── 5. SettingsPanel ─────────────────────────────────────────

class TestSettingsPanel(_UIBase):
    """SettingsPanel 滑块、全屏按钮测试。"""

    def test_settings_roundtrip(self) -> None:
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from systems.preferences import Preferences

        with TemporaryDirectory() as folder:
            path = Path(folder) / "preferences.json"
            audio = self._mock_audio
            panel = SettingsPanel(self._mock_batch, self._mock_group, 1280, 720,
                                  audio_manager=audio)
            panel.apply_preferences(Preferences(path))
            panel.show()
            panel.ui.by_id["overlay"].set_value(0.25)
            panel.select_page(2)
            panel.ui.by_id["speed"].set_value(110)
            panel.ui.by_id["delay"].set_value(2.5)
            panel.select_page(3)
            panel.ui.by_id["master"].set_value(0)
            panel.hide()
            panel.apply_preferences(Preferences(path))
            panel.show()
            self.assertEqual(panel.page, 3)
            self.assertEqual(panel.ui.by_id["master"].current, 0)
            panel.select_page(0)
            self.assertEqual(panel.ui.by_id["overlay"].current, 0.25)
            panel.select_page(2)
            self.assertEqual(panel.ui.by_id["speed"].current, 110)
            self.assertEqual(panel.ui.by_id["delay"].current, 2.5)
            audio.set_volume.assert_any_call("master", 0.0)
            path.write_text('{"speed":-3,"bgm":true}', encoding="utf-8")
            prefs = Preferences(path)
            self.assertEqual(prefs.values["speed"], 60)
            self.assertEqual(prefs.values["bgm"], 1)

    def test_tab_switches_and_help(self) -> None:
        panel = SettingsPanel(self._mock_batch, self._mock_group, 1280, 720)
        panel.show()
        self.assertEqual(len(panel.pages), 6)
        panel.handle_click(1170, 600)
        self.assertEqual(panel.page, 5)
        panel.motion(390, 400)
        self.assertIn("Shift + F2", panel.ui.by_id["help"].text)
        panel.handle_click(470, 600)
        self.assertTrue(panel.pages[1].visible)
        self.assertFalse(panel.pages[5].visible)
        panel.handle_click(990, 600)
        panel.handle_click(320, 393)
        self.assertFalse(panel.preferences.confirm["save"])
        panel.reset_defaults()
        self.assertTrue(panel.preferences.confirm["save"])
        panel.hide()

    def test_reordered_pages_drive_tabs_and_bindings(self) -> None:
        from systems.files import ResourceFiles
        from ui import load_extension
        from pathlib import Path

        files = ResourceFiles("resources")
        layout = files.read_json("ui/settings.json")
        items = layout["root"]["children"]
        pages = [item for item in items if item["type"] == "SettingsPage"]
        layout["root"]["children"] = [
            item for item in items if item["type"] != "SettingsPage"
        ] + [pages[3], pages[0]]
        resources = MagicMock()
        resources.read_json.return_value = layout
        panel = SettingsPanel(self._mock_batch, self._mock_group, 1280, 720)
        panel.configure(resources, "ui/alternate.json", load_extension(Path("components/spring.py")))
        panel.show()
        self.assertEqual([p.title for p in panel.pages], ["声音", "显示"])
        panel.handle_click(1010, 600)
        self.assertTrue(panel.pages[1].visible)
        panel.select_page(2)
        self.assertTrue(panel.pages[0].visible)
        panel.hide()
        resources.read_json.assert_called_once_with("ui/alternate.json")

    def test_settings_click_outside(self) -> None:
        panel = SettingsPanel(
            self._mock_batch, self._mock_group, 1280, 720,
            audio_manager=self._mock_audio, window=self._mock_window,
        )
        panel.show()
        # 点击左上角（面板外）
        result = panel.handle_click(0, 0)
        self.assertTrue(result)
        self.assertFalse(panel.visible)

    def test_settings_slider_drag(self) -> None:
        panel = SettingsPanel(
            self._mock_batch, self._mock_group, 1280, 720,
            audio_manager=self._mock_audio, window=self._mock_window,
        )
        panel.show()

        panel.select_page(3)
        # 先模拟点击滑块手柄开始拖动
        bgm_slider = panel.ui.by_id["bgm"]
        hx = bgm_slider.knob_x
        hy = 720 - bgm_slider.track.y - bgm_slider.track.height / 2
        panel.handle_click(hx, hy)
        self.assertIs(panel.ui.capture, bgm_slider)

        # 拖动到滑轨最右端
        bar_right = bgm_slider.track.x + bgm_slider.track.width
        panel.handle_mouse_drag(bar_right, hy)
        # 值应接近 1.0
        self.assertAlmostEqual(bgm_slider.current, 1.0, delta=0.05)

        # 释放
        panel.handle_mouse_release(0, 0)
        self.assertIsNone(panel.ui.capture)

    def test_settings_click_fullscreen_toggle(self) -> None:
        w = self._mock_window
        panel = SettingsPanel(
            self._mock_batch, self._mock_group, 1280, 720,
            audio_manager=self._mock_audio, window=w,
        )
        panel.show()

        # 点击全屏按钮
        r = panel.ui.by_id["fullscreen"].bounds
        self.assertIsNotNone(r)
        cx = r.x + r.width / 2
        cy = 720 - r.y - r.height / 2
        panel.handle_click(cx, cy)

        w.set_fullscreen.assert_called_once_with(True)


# ── 6. UIManager ─────────────────────────────────────────────

class TestUIManager(_UIBase):
    """UIManager 组件装配、事件路由测试。"""

    def test_uimanager_constructs_components(self) -> None:
        ui = UIManager(
            self._mock_batch, self._mock_group, 1280, 720,
            event_bus=self._mock_event_bus,
            audio_manager=self._mock_audio,
            window=self._mock_window,
        )
        self.assertIsNotNone(ui.dialog)
        self.assertIsNotNone(ui.choice)
        self.assertIsNotNone(ui.backlog)
        self.assertIsNotNone(ui.settings)

    def test_uimanager_routes_click_to_settings(self) -> None:
        ui = UIManager(
            self._mock_batch, self._mock_group, 1280, 720,
            event_bus=self._mock_event_bus,
            audio_manager=self._mock_audio,
            window=self._mock_window,
        )
        ui.settings.show()

        # 点击面板外部（左上角）→ 应关闭 settings
        ui._on_click(x=5, y=5)
        self.assertFalse(ui.settings.visible)

    def test_dialog_toolbar_and_modal_pause(self) -> None:
        ui = UIManager(self._mock_batch, self._mock_group, 1280, 720,
                       event_bus=self._mock_event_bus)
        ui.dialog.show_text("甲", "测试对话")
        ui._on_click(x=1013, y=55)
        self.assertTrue(ui.settings.visible)
        ui.update(1.0)
        self.assertEqual(ui.dialog._visible_chars, 0)
        ui.settings.hide()
        ui._on_click(x=1089, y=55)
        self.assertFalse(ui.dialog.visible)
        ui._on_click(x=100, y=100)
        self.assertTrue(ui.dialog.visible)
        self.assertEqual(ui.dialog.get_history(), [])
        ui._on_click(x=861, y=55)
        self.assertTrue(ui.dialog.auto)
        ui._on_click(x=937, y=55)
        self.assertTrue(ui.backlog.visible)

    def test_return_to_title_only_in_story_settings(self) -> None:
        bus = self._mock_event_bus
        ui = UIManager(self._mock_batch, self._mock_group, 1280, 720, event_bus=bus)
        ui.dialog.show_text("", "开场旁白")
        self.assertFalse(ui.dialog.activate_tool(288, 55))
        ui._on_click(x=1013, y=55)
        button = ui.settings.ui.by_id["return_title"]
        self.assertTrue(button.visible)
        b = button.bounds
        ui._on_click(x=b.x+b.width/2, y=720-b.y-b.height/2)
        bus.emit.assert_called_once_with("story_menu", mode="title")
        self.assertTrue(ui.settings.visible)
        ui.settings.hide()
        ui.settings.show()
        self.assertFalse(ui.settings.ui.by_id["return_title"].visible)

    def test_project_dialogue_uses_moved_toolbar_and_bindings(self):
        from systems.files import ResourceFiles
        files = ResourceFiles("resources")
        layout = files.read_json("ui/dialogue.json")
        left = next(n for n in layout["root"]["children"] if n["type"] == "Container")
        left["style"]["x"] += 200
        assets = MagicMock()
        assets.read_json.return_value = layout
        bus = self._mock_event_bus
        ui = UIManager(self._mock_batch, self._mock_group, 1280, 720, event_bus=bus)
        ui.dialog.configure(assets, "ui/custom.json", None)
        ui.dialog.show_text("", "原文")
        ui.dialog.show_text("穹", "再见")
        assets.read_json.assert_called_once_with("ui/custom.json")
        ui.update(.5)
        ui.dialog.set_opacity(.5)
        self.assertEqual(ui.dialog.ui.nodes[0].opacity, 128)
        self.assertEqual(ui.dialog.ui.by_id["speaker"].text, "穹")
        self.assertEqual(ui.dialog.ui.by_id["body"].text, "再见")
        self.assertFalse(ui.dialog.activate_tool(136, 55))
        ui._on_click(x=336, y=55)
        bus.emit.assert_called_with("story_menu", mode="save")

    def test_choice_keeps_save_accessible(self) -> None:
        bus = self._mock_event_bus
        ui = UIManager(self._mock_batch, self._mock_group, 1280, 720, event_bus=bus)
        ui.dialog.show_text("澪", "你听到什么？")
        ui.choice.show([("递给穹", 0), ("接着哼", 1)])
        ui._on_click(x=136, y=55)
        bus.emit.assert_called_with("story_menu", mode="save")
        self.assertTrue(ui.choice.visible)

    def test_long_history_is_windowed(self) -> None:
        viewer = BacklogViewer(self._mock_batch, self._mock_group, 1280, 720)
        viewer.show([{"speaker": "穹", "text": str(i)} for i in range(450)])
        self.assertLessEqual(len(viewer.view.rows), 7)
        self.assertGreater(viewer.view.first, 440)
        viewer.handle_scroll(9999)
        viewer.update(1 / 60)
        self.assertEqual(viewer.view.first, 0)
        self.assertEqual(viewer.view.rows[0].children[1].text, "0")

    def test_uimanager_routes_scroll_to_backlog(self) -> None:
        ui = UIManager(
            self._mock_batch, self._mock_group, 1280, 720,
            event_bus=self._mock_event_bus,
            audio_manager=self._mock_audio,
            window=self._mock_window,
        )
        ui.backlog.show([{"text": str(i)} for i in range(10)])
        ui._on_scroll(scroll_y=2.0)
        self.assertLess(ui.backlog.view.offset, ui.backlog.view.maximum)
