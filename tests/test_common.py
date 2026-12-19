"""共通线的全部选项路径，直接驱动运行时的命令协程。"""
from itertools import product
from pathlib import Path
from types import SimpleNamespace

import tests._mocks
from src.script.executor import ScriptExecutor
from src.script.commands import DialogueCommand, ChoiceCommand, SoundCommand, BGMCommand, SceneCommand, ShowCommand
from src.script.parser import parse

SCRIPT = "resources/scripts/common.ws"


class Recorder:
    def __init__(self):
        self.lines = []
        self.ended = False

    def emit(self, event, **data):
        if event == "dialogue":
            self.lines.append(data["text"])
        if event == "scene_end":
            self.ended = True


def walk(decisions):
    bus = Recorder()
    game = SimpleNamespace(events=bus, config=SimpleNamespace(debug=False))
    exe = game.script_executor = ScriptExecutor(game)
    exe.load(SCRIPT)
    exe.start()
    branch = 0
    for _ in range(4000):
        exe.update()
        if exe.checkpoint is not None:
            assert exe.can_resume(exe.checkpoint)
            if isinstance(exe.current_command, DialogueCommand):
                exe.on_dialogue_next()
            else:
                assert isinstance(exe.current_command, ChoiceCommand)
                exe.on_choice_selected(decisions[branch])
                branch += 1
        if not exe.running:
            break
    assert bus.ended and branch == 5
    assert exe.flags["common_clear"] and "共通线完" in bus.lines[-1]
    for index, pair in enumerate([("told_sora", "trusted_mio"), ("share_ear", "sang_together"),
                                   ("kept_paper", "carried_bucket"), ("fresh_tape", "private_copy"),
                                   ("headphones_only", "tapped_back")]):
        assert exe.flags[pair[decisions[index]]]
        assert pair[1-decisions[index]] not in exe.flags
    return len(bus.lines), sum(map(len, bus.lines))


def test_all_paths():
    for decisions in product((0, 1), repeat=5):
        walk(decisions)


def test_checkpoint_before_every_choice():
    game = SimpleNamespace(events=Recorder(), config=SimpleNamespace(debug=False))
    exe = game.script_executor = ScriptExecutor(game)
    exe.load(SCRIPT)
    exe.start()
    seen = 0
    for _ in range(4000):
        exe.update()
        if not exe.running:
            break
        if exe.waiting_choice:
            restored = ScriptExecutor(game)
            restored.load(SCRIPT)
            restored.resume_at(exe.checkpoint, exe.flags)
            game.script_executor = restored
            restored.update()
            restored.update()
            assert restored.waiting_choice and restored.checkpoint == exe.checkpoint
            assert restored.flags == exe.flags
            restored.on_choice_selected(0)
            exe = restored
            seen += 1
        elif exe.checkpoint is not None:
            exe.on_dialogue_next()
    assert seen == 5 and game.events.ended and exe.flags["common_clear"]


def test_assets():
    cmds, _ = parse(SCRIPT, debug=False)
    root = Path("resources")
    for cmd in cmds:
        if isinstance(cmd, ShowCommand):
            assert (root / "images" / f"{cmd.char}-{cmd.pose}.png").is_file()
        if isinstance(cmd, SceneCommand):
            assert (root / "images" / f"{cmd.scene_id}.png").is_file()
        if isinstance(cmd, BGMCommand) and cmd.track != "静默":
            assert (root / "bgm" / f"{cmd.track}.mp3").is_file()
        if isinstance(cmd, SoundCommand):
            assert (root / "se" / f"{cmd.clip}.wav").is_file()
