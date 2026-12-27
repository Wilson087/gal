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
            g._on_scene_start(scene_id="放送室")
            g._on_show(char="穹", pose="认真", position="left")
            actor = g._char_sprites["穹"]
            actor.move_to(actor.x+100, 40, 1.)
            actor.set_opacity(180)
            g.update(.1)
            at = actor.snapshot()
            timer = g._fade_remaining
            for open_menu in (ui.show_story_settings, lambda: ui.backlog.show([]),
                              lambda: g.open_story_menu("save"), w.on_deactivate):
                open_menu()
                w.on_draw()
                g.update(.28)
                assert actor.snapshot() == at and timer == g._fade_remaining
                if g.paused:
                    w.on_activate()
                else:
                    g.handle_escape()
            g._on_pose("穹", "开心")
            assert actor is g._char_sprites["穹"] and actor.snapshot() == at
            g._on_pose("穹", "missing")
            assert g._poses["穹"].pose == "开心"
            g._story_action("quick_save", 0)
            stage = g.quick_saves.load(0)
            assert g._apply_save_data(stage)
            restored = g._char_sprites["穹"]
            assert not actor.alive and restored.snapshot() == at and not g._fade_remaining
            g.update(1.)
            assert abs(restored.x-at["x.target"]) < .01 and restored.y == 40
            center = restored.x+restored.sprite.width/2
            height = restored.sprite.height
            g._portrait_files["穹", "校服-S"] = "images/春日野穹-校服-S.png"
            g._on_pose("穹", "校服-S")
            assert g._poses["穹"].pose == "校服-S" and restored.sprite.image.height == 522
            assert abs(restored.x+restored.sprite.width/2-center)<1
            assert abs(restored.sprite.height-height)<1
            g._on_show(char="穹", pose="柠檬", position="right")
            model = g._char_sprites["穹"]
            initial_pose = model.snapshot()
            assert g._mark("sora_close", False, False) == .54
            model.update(.27)
            halfway = model.snapshot()
            model.update(.27)
            end = model.snapshot()
            assert abs(model.x + model.sprite.width/2 - 640) < 1 and model.y == -46
            model.restore(halfway)
            model.update(.27)
            assert model.snapshot() == end
            model.restore(initial_pose)
            g._mark("sora_close", True, False)
            assert model.snapshot() == end
            g._settle()
            g._start_new_game()
            for _ in range(7):
                g.update(.1)
            g._story_action("quick_save", 0)
            dialogue = g.quick_saves.load(0)
            assert dialogue.extra_data["identity"]["kind"] == "dialogue"
            for i in range(6):
                g.variable_bank["progress"] = {"step": i}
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
            # 从个人线回到第三次选择。预览和取消均不改变执行器、历史与磁盘存档。
            for _ in range(5):
                g.update(.1)
            g.variable_bank["future"] = 7
            g.variable_bank["progress"]["step"] = 100
            initial = g.script_executor
            original = ui.dialog.history_with_current()
            files = {p:p.read_bytes() for p in Path(root).rglob("slot_*.json")}
            unlocks = g.flags.copy()
            read_ids = g._read_ids.copy()
            prefs = ui.settings.preferences.values.copy()
            ui.backlog.show(original)
            assert len(ui.backlog._choices) == 6
            row = ui.backlog._choices[2]
            for _ in range(4):
                ui.backlog.locate(-1)
                g.update(.1)
            view = ui.backlog.view
            assert view.first <= row
            button = next(
                c for c in view.rows[row-view.first].children if c.bindings.get("visible") == "replayable")
            x, y = int(button.bounds.x+60), int(720-button.bounds.y-22)
            g.on_click(x,y)
            assert g.story_menu.mode == "rewind"
            g.handle_escape()
            assert ui.backlog.visible and g.script_executor is initial and ui.dialog.history_with_current() == original
            point = g._rewinds[row]
            position = point.line_index
            point.line_index += 1
            g.on_click(x,y)
            g.on_click(720,285)
            assert g.script_executor is initial and ui.backlog.visible and ui.dialog.history_with_current() == original
            point.line_index = position
            g.handle_escape()
            with patch.object(g.resource_manager, "get_image", return_value=None):
                g.on_click(x,y)
                g.on_click(720,285)
                assert g.script_executor is initial and ui.backlog.visible and g.story_menu.mode == "rewind_error"
                g.handle_escape()
            g.on_click(x,y)
            g.on_click(720,285)
            for _ in range(3):
                g.update(.1)
            assert ui.choice.visible and not ui.backlog.visible
            assert g.script_executor.flags == saves[2].flags
            assert g.script_executor.checkpoint == saves[2].line_index
            assert g.variable_bank == {"progress": {"step": 2}}
            assert g._scene_id == saves[2].background_id and g._track == saves[2].bgm_file
            assert g._poses.keys() == {c.char_id for c in saves[2].characters_on_screen}
            assert ui.dialog.history_with_current() == original[:row]
            assert g.flags == unlocks and g._read_ids == read_ids and ui.settings.preferences.values == prefs
            assert max(g._rewinds) == row and len(g._rewinds) == 3
            assert files == {p:p.read_bytes() for p in Path(root).rglob("slot_*.json")}
            ui.choice.handle_key(1)
            ui.choice.handle_key(1)
            ui.choice.handle_key(0)
            for _ in range(4):
                g.update(.1)
            assert g.script_executor.flags["carried_bucket"] and "kept_paper" not in g.script_executor.flags
            assert g._apply_save_data(saves[4])
            assert not g._rewinds
            summaries = [g.story_menu.summary(s) for s in saves]
            assert len({s[:19] for s, _ in summaries}) == 6
            assert all(previous for _, previous in summaries)
            for auto in (False, True):
                assert g._apply_save_data(saves[0])
                ui.dialog.set_auto(auto)
                for _ in range(3):
                    g.update(.1)
                assert ui.dialog.ui.by_id["auto"].text == "等待选择"
                from main import key
                w.on_key_press(key.F6, 0)
                assert ui.dialog.auto == auto
                g.on_click(867, 55)
                assert ui.dialog.auto == auto
                w.on_key_press(key.F5, 0)
                g.handle_escape()
                g.open_story_menu("load")
                g.on_click(255, 460)
                assert g.story_menu.confirm == 1
                g.handle_escape()
                g.handle_escape()
                g.update(8.)
                assert ui.choice.visible and ui.dialog.auto == auto
                w.on_key_press(key.ENTER, 0)
                assert ui.choice.visible
                w.on_key_press(key.ENTER, 0)
                assert not ui.choice.visible and ui.dialog.auto == auto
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
            # 先等孩子说完「鸭子」，再执行延后的换脸。
            assert g._apply_save_data(saves[3])
            for _ in range(3):
                g.update(.1)
            ui.choice.handle_key(1)
            ui.choice.handle_key(0)
            for _ in range(800):
                g.update(.025)
                if g.script_executor.checkpoint is not None:
                    if "妈妈，有鸭子" in ui.dialog._full_text:
                        break
                    ui.dialog.finish()
                    ui.dialog.handle_click(0,0)
            assert g._poses["穹"].pose == "认真" and ui.dialog.cursor == 0
            g.update(.7)
            assert ui.dialog.cursor == 1 and g._poses["穹"].pose == "认真"
            g.update(.4)
            assert ui.dialog.cursor == 2 and g._poses["穹"].pose == "开心"
            # 广播分支使用相同的检查点分别走手动、自动及快进。
            for branch in (0, 1):
                for mode in ("manual", "auto", "skip"):
                    assert g._apply_save_data(saves[4])
                    for _ in range(3):
                        g.update(.1)
                    for _ in range(branch+1):
                        ui.choice.handle_key(1)
                    ui.choice.handle_key(0)
                    if mode == "skip":
                        g.start_skip(held=False)
                    ui.dialog.set_auto(mode == "auto")
                    with patch.object(g, "_play_clip", wraps=g._play_clip) as clip:
                        for _ in range(1800):
                            g.update(.1)
                            if ui.dialog._full_text.startswith("十七点零分零四秒"):
                                break
                            if mode == "manual" and g.script_executor.checkpoint is not None:
                                ui.dialog.handle_click(0,0)
                        assert g._scene_id == "候船亭" and not g._poses
                        assert g.script_executor.flags["tapped_back" if branch else "headphones_only"]
                        horns = [c for c in clip.call_args_list if c.args == ("se", "horn")]
                        assert len(horns) == (0 if mode == "skip" else 1)
                        if mode != "skip":
                            g._story_action("quick_save", 0)
                            assert g._apply_save_data(g.quick_saves.load(0))
                            for _ in range(4):
                                g.update(.1)
                            assert len([c for c in clip.call_args_list if c.args == ("se", "horn")]) == 1
                    g.fast_forward = False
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
                    if ui.choice.visible:
                        break
                assert ui.choice.visible and g.script_executor.flags[route+"_first_clear"]
                assert g._scene_id == ("柠檬冰店", "新港渡轮")[direction]
                g._story_action("quick_save", 0)
                assert g._apply_save_data(g.quick_saves.load(0))
                for _ in range(4):
                    g.update(.1)
                assert ui.choice.visible
                ui.choice.handle_key(1)
                ui.choice.handle_key(0)
                g.start_skip(held=False)
                for _ in range(500):
                    g.update(.15)
                    if g.state.name == "TITLE":
                        break
                assert g.state.name == "TITLE" and g.script_executor.flags[route+"_second_clear"]
                assert g.flags[("boat_seen", "phones_seen")[direction]]
                assert not g.script_executor.flags.get(("mio" if direction == 0 else "sora")+"_route")
            assert g._apply_save_data(saves[5])
            for _ in range(3):
                g.update(.1)
            ui.choice.handle_key(1)
            ui.choice.handle_key(1)
            ui.choice.handle_key(0)
            heard = []
            with patch.object(g, "_stage_sound", wraps=g._stage_sound) as sound:
                for _ in range(500):
                    g.update(.05)
                    if not g.script_executor.checkpoint:
                        continue
                    cue = g.script_executor.current_command.cue
                    if cue:
                        heard.append(cue)
                    if cue == "door_out":
                        assert g.audio._stage.source.audio_format.channels == 2
                        assert ui.dialog.delay > 1 and ui.dialog._visible_chars == 0
                        wait = ui.dialog.delay
                        ui.backlog.show(ui.dialog.history_with_current())
                        g.update(1.)
                        assert not g.audio._stage.playing and ui.dialog.delay == wait
                        g.handle_escape()
                        g.update(.1)
                        assert g.audio._stage.playing
                    if "再不进来" in ui.dialog._full_text:
                        g.update(.4)
                        assert ui.dialog.cursor == 1
                        assert g._poses["澪"].pose == "落寞"
                        g._story_action("quick_save", 0)
                        count = sound.call_count
                        assert g._apply_save_data(g.quick_saves.load(0))
                        assert g._poses["澪"].pose == "录音"
                        for _ in range(5):
                            g.update(.1)
                        assert sound.call_count == count and g._poses["澪"].pose == "落寞"
                    if cue == "sync":
                        g._story_action("quick_save", 0)
                        count = sound.call_count
                        assert g._apply_save_data(g.quick_saves.load(0))
                        for _ in range(4):
                            g.update(.1)
                        assert sound.call_count == count
                    g.update(2.4)
                    if cue == "open":
                        break
                    ui.dialog.finish()
                    ui.dialog.handle_click(0, 0)
                assert {"door_out","steps","inside","outside","latch","sync","open"} <= set(heard)
                assert [call.args[0] for call in sound.call_args_list] == [
                    "door_out","door_latch","door_steps","door_latch","door_sync","door_latch"]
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
