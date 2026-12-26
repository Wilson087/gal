"""面板导航、删除确认及文件异常。只在独立临时目录中运行。"""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import tests._mocks
from src.core.state import SaveData
from src.graphics.slots import DeleteButton, StoryMenu
from ui import MemoryRenderer
from src.systems.save_system import SaveSystem


class TestStoryMenu(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.saves = SaveSystem(self.root)
        self.action = MagicMock()
        self.menu = StoryMenu(MagicMock(), self.saves, self.action)
        self.menu.ui.renderer = MemoryRenderer()
        self.addCleanup(self.menu.close)

    def delete_count(self):
        return sum(isinstance(item, DeleteButton) and item.visible for item in self.menu.ui.nodes)

    def test_delete_is_explicit_and_local(self):
        self.saves.save(1, SaveData())
        self.saves.save_thumbnail(1, b"thumbnail")
        self.saves.save(2, SaveData())
        for mode in ("save", "load"):
            self.menu.show(mode)
            self.assertEqual(self.delete_count(), 2)
            self.menu.click(575, 478, True)
            self.assertTrue(self.menu.deleting)
            self.menu.click(520, 285, True)
            self.assertEqual(self.saves.list_slots(), [1, 2])
            self.assertTrue(self.saves.get_thumbnail_path(1).exists())
        self.menu.click(575, 478, False)
        self.menu.click(740, 287, False)
        self.assertEqual(self.saves.list_slots(), [2])
        self.assertFalse(self.saves.get_thumbnail_path(1).exists())
        self.assertEqual(self.menu.mode, "load")
        self.assertEqual(self.delete_count(), 1)
        self.action.assert_not_called()

    def test_keyboard_confirmation_does_not_fall_through(self):
        self.menu.show("title")
        self.menu.navigate(0, True)
        self.action.assert_not_called()
        self.assertFalse(self.menu.mode)
        self.menu.show("title")
        self.menu.navigate(1, True)
        self.menu.navigate(1, True)
        self.menu.navigate(0, True)
        self.action.assert_called_once_with("title", 0)

    def test_final_page_and_zero_slot(self):
        self.saves.save(0, SaveData())
        self.menu.show("save", page=16)
        self.menu.click(1005, 358, True)
        self.assertEqual(self.menu.confirm, 0)
        self.menu.back()
        self.assertEqual((self.menu.mode, self.menu.page), ("save", 16))
        self.assertIsNotNone(self.saves.load(0))
        self.menu.click(1005, 358, True)
        self.menu.click(740, 285, True)
        self.assertIsNone(self.saves.load(0))
        self.assertEqual(self.menu.page, 16)
        self.menu.back()
        self.assertFalse(self.menu.mode)

    def test_back_cancels_overwrite_and_load(self):
        self.saves.save(7, SaveData())
        for mode in ("save", "load"):
            self.menu.show(mode, page=1)
            self.menu.click(265, 460, True)
            self.assertEqual(self.menu.confirm, 7)
            self.menu.back()
            self.assertEqual((self.menu.mode, self.menu.page, self.menu.confirm), (mode, 1, None))
            self.menu.back()
            self.assertFalse(self.menu.mode)
        self.action.assert_not_called()

    def test_replaced_save_is_preserved(self):
        self.saves.save(1, SaveData())
        self.menu.show("load")
        self.menu.click(575, 478, False)
        self.saves.save(1, SaveData(label_name="new-progress"))
        self.menu.click(740, 285, False)
        self.assertEqual(self.saves.load(1).label_name, "new-progress")

    def test_corrupt_save_can_be_removed(self):
        path = self.root / "slot_001.json"
        path.write_text("[]", encoding="utf8")
        self.menu.show("load")
        self.menu.click(575, 478, False)
        self.menu.click(740, 285, False)
        self.assertFalse(path.exists())

    def test_failed_delete_keeps_thumbnail(self):
        self.saves.save(1, SaveData())
        self.saves.save_thumbnail(1, b"thumbnail")
        self.menu.show("save")
        self.menu.click(575, 478, True)
        with patch.object(Path, "unlink", side_effect=PermissionError) as unlink:
            self.menu.click(740, 285, True)
            unlink.assert_called_once()
        self.assertIsNotNone(self.saves.load(1))
        self.assertTrue(self.saves.get_thumbnail_path(1).exists())
        self.assertFalse(self.menu.deleting)

    def test_replaced_save_cancels_overwrite_and_load(self):
        for mode in ("save", "load"):
            self.saves.save(1, SaveData())
            self.menu.show(mode)
            self.menu.click(256, 460, True)
            self.assertEqual(self.menu.confirm, 1)
            self.saves.save(1, SaveData(label_name="another-progress"))
            self.menu.click(740, 285, True)
            self.assertIsNone(self.menu.confirm)
            self.assertEqual(self.saves.load(1).label_name, "another-progress")
        self.action.assert_not_called()

    def test_mouse_hover_does_not_arm_enter(self):
        self.saves.save(1, SaveData())
        self.menu.show("save")
        self.menu.click(575, 478, True)
        self.menu.motion(740, 285)
        self.menu.navigate(0, True)
        self.assertFalse(self.menu.deleting)
        self.assertEqual(self.saves.list_slots(), [1])
        self.menu.click(575, 478, True)
        self.menu.motion(520, 285)
        self.menu.navigate(1, True)
        self.menu.navigate(0, True)
        self.assertEqual(self.saves.list_slots(), [1])
        self.assertFalse(self.menu.deleting)

    def test_no_confirmation_and_title_load(self):
        self.saves.save(1, SaveData())
        for mode, in_game in (("load", False), ("save", True), ("load", True)):
            self.menu.confirmations[mode] = not in_game
            self.menu.show(mode)
            self.menu.click(256, 460, in_game)
            self.action.assert_called_once_with(mode, 1)
            self.action.reset_mock()
        self.menu.click(575, 478, True)
        self.assertTrue(self.menu.deleting)

    def test_custom_capacity_layout_and_navigation(self):
        from systems.files import ResourceFiles
        from ui import load_extension
        files = ResourceFiles("resources")
        layout = files.read_json("ui/slots.json")
        items = layout["root"]["children"][0]["children"]
        grid = next(item for item in items if item["type"] == "SlotGrid")
        grid["props"]["capacity"] = 4
        grid["style"]["x"] = 100
        resources = MagicMock()
        resources.read_json.side_effect = lambda path: layout if path == "alt.json" else files.read_json(path)
        self.menu.configure(resources, "alt.json", "ui/confirm.json", load_extension(Path("components/spring.py")))
        self.saves.save(0, SaveData())
        self.menu.show("save")
        self.menu.click(220, 460, True)
        self.action.assert_not_called()
        self.menu.navigate(-1, True)
        self.menu.navigate(0, True)
        self.assertEqual(self.menu.page, 1)
        self.menu.click(244, 132, True)
        self.menu.click(244, 132, True)
        self.assertEqual(self.menu.ui.by_id["page"].text, "25   /   25")
        self.menu.click(770, 246, True)
        self.assertEqual(self.menu.confirm, 0)
        self.menu.click(740, 285, True)
        self.action.assert_called_once_with("save", 0)
        self.menu.close()
        self.assertFalse(self.menu.ui.renderer.frames)

    def test_project_dialog_modes_and_partial_configuration(self):
        from systems.files import ResourceFiles
        from ui import load_extension
        files = ResourceFiles("resources")
        self.menu.configure(files, None, "ui/confirm.json", load_extension(Path("components/spring.py")))
        self.menu.show("about", message="测试")
        self.menu.click(750, 285, False)
        self.action.assert_not_called()
        self.menu.click(640, 285, False)
        self.assertFalse(self.menu.mode)
        for mode in ("reset", "quick_load", "quick_save", "title", "quit"):
            self.menu.show(mode)
            self.menu.click(720, 285, True)
            self.action.assert_called_once_with(mode, 0)
            self.action.reset_mock()
        self.menu.show("save")
        self.menu.click(250, 460, True)
        self.action.assert_called_once_with("save", 1)
