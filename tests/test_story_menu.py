"""面板导航、删除确认及文件异常。只在独立临时目录中运行。"""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import tests._mocks
from src.core.state import SaveData
from src.graphics.slots import StoryMenu
from src.systems.save_system import SaveSystem
from tests.test_ui import _make_mock_shape


class TestStoryMenu(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.saves = SaveSystem(self.root)
        self.action = MagicMock()
        self.menu = StoryMenu(MagicMock(), self.saves, self.action)
        shapes = patch("src.graphics.slots.pyglet.shapes.RoundedRectangle", side_effect=_make_mock_shape)
        shapes.start()
        self.addCleanup(shapes.stop)
        self.addCleanup(self.menu.close)

    def test_delete_is_explicit_and_local(self):
        self.saves.save(1, SaveData())
        self.saves.save_thumbnail(1, b"thumbnail")
        self.saves.save(2, SaveData())
        for mode in ("save", "load"):
            self.menu.show(mode)
            self.assertEqual(len(self.menu.delete_buttons), 2)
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
        self.assertEqual(len(self.menu.delete_buttons), 1)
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
