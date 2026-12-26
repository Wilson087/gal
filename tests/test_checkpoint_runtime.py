"""隔离玩家目录，动态采集真实剧情的选择存档。"""
from pathlib import Path
import subprocess
import sys
import textwrap
import pytest


@pytest.mark.skipif(sys.platform != "win32", reason="Windows OpenGL")
def test_choice_identity():
    code = """
        from pathlib import Path
        import sys, tempfile, pyglet
        from copy import deepcopy
        from unittest.mock import patch
        sys.path.insert(0, "src")
        pyglet.options.audio = ("silent",)
        from main import GameWindow, AppConfig, Project
        original = pyglet.window.Window.__init__
        def hidden(self, *args, **kwargs):
            original(self, *args, visible=False, **kwargs)
        with tempfile.TemporaryDirectory() as root:
            cfg = AppConfig.from_project(Project.load(Path(".")))
            cfg.save_path = root
            with patch.object(pyglet.window.Window, "__init__", hidden):
                w = GameWindow(cfg)
            g = w._game
            g._start_new_game()
            ui = g.ui_manager
            saves = []
            for _ in range(7):
                g.update(.1)
            g._story_action("quick_save", 0)
            dialogue = g.quick_saves.load(0)
            assert dialogue.extra_data["identity"]["kind"] == "dialogue"
            for i in range(6):
                g.start_skip(held=False)
                for _ in range(1000):
                    g.update(.15)
                    if ui.choice.visible:
                        break
                assert ui.choice.visible
                g._story_action("save", i+1)
                saves.append(g.save_system.load(i+1))
                if i == 0:
                    g._story_action("quick_save", 0)
                g.story_menu.close()
                ui.choice.handle_key(1)
                ui.choice.handle_key(0)
                g.update(.1)
            def snapshot():
                return (g.script_executor, g.script_executor.flags.copy(), g.flags.copy(),
                        ui.dialog.history_with_current(), g._scene_id, g._poses.copy(),
                        g.audio._bgm_player.source, g._track, dict(g._char_sprites),
                        {p:p.read_bytes() for p in Path(root).rglob("*.json")})
            before = snapshot()
            bad = deepcopy(saves[0])
            bad.line_index = saves[4].line_index
            print("choice indices", [s.line_index for s in saves], flush=True)
            assert not g._apply_save_data(bad), "错位的选择档被接受"
            assert before == snapshot()
            for field, value in (("choice_id", "other"), ("options", []), ("kind", "dialogue")):
                bad = deepcopy(saves[0])
                bad.extra_data["identity"][field] = value
                assert not g._apply_save_data(bad) and before == snapshot()
            for save in [*saves, g.quick_saves.load(0), dialogue]:
                assert save.version == 3
                save.extra_data["preview"] = "修改卡片摘要"
                assert g._apply_save_data(save)
                for _ in range(3):
                    g.update(.1)
                assert g.script_executor.checkpoint == save.line_index
                assert g.script_executor.waiting_choice == (save is not dialogue)
                assert g.script_executor.flags == save.flags
            for direction, route in enumerate(("sora", "mio")):
                assert g._apply_save_data(saves[5])
                for _ in range(3):
                    g.update(.1)
                assert ui.choice.visible
                w.on_draw()
                for _ in range(direction+1):
                    ui.choice.handle_key(1)
                ui.choice.handle_key(0)
                g.start_skip(held=False)
                for _ in range(500):
                    g.update(.15)
                    if g.state.name == "TITLE":
                        break
                assert g.state.name == "TITLE" and g.script_executor.flags[route+"_first_clear"]
                assert not g.script_executor.flags.get(("mio" if direction == 0 else "sora")+"_route")
            import json, hashlib
            path = Path(root, "slot_001.json")
            raw = json.loads(path.read_text(encoding="utf8"))["data"]
            raw["version"] = 2
            del raw["extra_data"]["identity"]
            checksum = hashlib.md5(json.dumps(raw, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            path.write_text(json.dumps(dict(data=raw, checksum=checksum)), encoding="utf8")
            old_bytes = path.read_bytes()
            legacy = g.save_system.load(1)
            assert legacy.version == 2 and g._apply_save_data(legacy)
            assert "旧存档" in g._notice.text and path.read_bytes() == old_bytes
            g.shutdown()
            w.close()
    """
    subprocess.run([sys.executable, "-c", textwrap.dedent(code)], check=True,
                   cwd=Path(__file__).resolve().parents[1], timeout=90)
