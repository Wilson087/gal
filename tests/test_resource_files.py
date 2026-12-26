"""资源目录替换、旧路径和存档中的剧本子目录。"""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock

import tests._mocks
from src.config import AppConfig
from src.core.game import Game
from src.core.events import GameState
from src.graphics.gallery import CGGallery, MusicRoom, CharacterViewer
from src.script.executor import ScriptExecutor
from src.script.parser import parse
from src.systems.files import ResourceFiles
from src.systems.save_system import SaveSystem


class TestResourceFiles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "外部资源"
        (self.root / "scripts/branch").mkdir(parents=True)
        (self.root / "data").mkdir()
        (self.root / "scripts/common.ws").write_text('"根目录"', encoding="utf8")
        (self.root / "scripts/branch/common.ws").write_text('"支线"', encoding="utf-8-sig")
        self.files = ResourceFiles(self.root)

    def test_text_and_bytes_share_root(self):
        path = "scripts/branch/common.ws"
        self.assertEqual(self.files.read_text(path), '"支线"')
        self.assertEqual(self.files.read_bytes(path), (self.root / path).read_bytes())
        with self.files.open_text(path) as stream:
            self.assertEqual(Path(stream.name), (self.root / path).resolve())
        self.assertTrue(stream.closed)
        cmds, _ = parse(path, resources=self.files, debug=False)
        self.assertEqual(cmds[0].text, "支线")

    def test_config_paths_and_errors(self):
        path = self.root / "data/music.json"
        path.write_text('{"tracks":[]}', encoding="utf8")
        for name in ("data/music.json", "resources/data/music.json", str(path)):
            self.assertEqual(self.files.read_json(name), {"tracks": []})
        self.assertEqual(self.files.config_path("resources/scripts"), "scripts")
        self.assertEqual(self.files.config_path(str(self.root / "scripts")), "scripts")
        with self.assertRaises(FileNotFoundError):
            self.files.read_json("data/missing.json")
        for malformed in ("[1]", "{"):
            path.write_text(malformed, encoding="utf8")
            with self.assertRaises(ValueError):
                self.files.read_json("data/music.json")

    def test_no_escape_or_fallback_to_game_directory(self):
        outside = self.root.parent / "outside.json"
        outside.write_text("{}", encoding="utf8")
        for path in ("../outside.json", str(outside)):
            with self.assertRaises(ValueError):
                self.files.read_json(path)
        with self.assertRaises(FileNotFoundError):
            self.files.read_json("data/characters.json")
        with self.assertRaises(FileNotFoundError):
            parse("scripts/prologue.ws", resources=self.files, debug=False)

    def test_all_catalogs_use_injected_root(self):
        cfg = AppConfig(resource_root=str(self.root))
        info = {"cgs": [{"id": "custom"}], "tracks": [{"id": "custom"}],
                "characters": {"custom": {"name": "测试", "parts": {}}}}
        for name in (cfg.gallery_data, cfg.music_data, cfg.character_data):
            (self.root / name).write_text(json.dumps(info), encoding="utf8")
        args = (MagicMock(), MagicMock(), 1280, 720, self.files)
        cg = CGGallery(*args, flags={}, config_path=cfg.gallery_data)
        music = MusicRoom(*args, flags={}, audio_manager=MagicMock(), config_path=cfg.music_data)
        viewer = CharacterViewer(*args, config_path=cfg.character_data)
        for page in (cg, music, viewer):
            page.load_config()
        self.assertEqual(cg._cg_list, info["cgs"])
        self.assertEqual(music._tracks, info["tracks"])
        self.assertEqual(viewer._characters, info["characters"])

    def test_nested_checkpoint_and_existing_filenames(self):
        cfg = AppConfig(resource_root=str(self.root), opening_script="branch/common.ws",
                        save_path=str(self.root.parent / "saves"))
        game = Game(cfg)
        game.resource_manager = self.files
        game.save_system = SaveSystem(cfg.save_path)
        for attr in ("main_menu", "ui_manager", "layers", "audio", "story_menu", "_scene_fade"):
            setattr(game, attr, MagicMock())
        game.ui_manager.dialog.get_history.return_value = []
        game.script_executor = ScriptExecutor(game, resources=self.files)
        game._start_new_game()
        self.assertEqual(game.state, GameState.NOVEL)
        game.script_executor.update()
        game.script_executor.update()
        game._story_action("save", 1)
        saved = game.save_system.load(1)
        self.assertEqual(saved.script_file, "branch/common.ws")
        self.assertTrue(game._apply_save_data(saved))
        self.assertEqual(game.script_executor.current_command.text, "支线")
        saved.script_file = "common.ws"
        saved.extra_data["preview"] = "根目录"
        self.assertFalse(game._apply_save_data(saved))
        saved.version = 2
        game.notify = MagicMock()
        self.assertTrue(game._apply_save_data(saved))
        game.notify.assert_called_once()
        self.assertEqual(game.script_executor.current_command.text, "根目录")
        saved.script_file = "../scripts/common.ws"
        self.assertFalse(game._apply_save_data(saved))
