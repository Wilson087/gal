"""共通线的全部选项路径，直接驱动运行时的命令协程。"""
import json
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
        self.positions = {}
        self.changes = []

    def emit(self, event, **data):
        if event == "scene_start":
            self.positions.clear()
        elif event == "show":
            self.positions[data["char"]] = (data["pose"], data["position"])
        elif event == "hide":
            self.positions.pop(data["char"], None)
        elif event == "pose":
            char = data["char"]
            old, position = self.positions[char]
            assert old != data["pose"]
            self.positions[char] = (data["pose"], position)
            self.changes.append((len(self.lines), char, data["pose"]))
        if event == "dialogue":
            self.lines.append(data["text"])
        if event == "scene_end":
            assert not self.ended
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
    assert bus.ended and branch == 7
    assert exe.flags["common_clear"] and any("共通线完" in line for line in bus.lines)
    route = ("sora", "mio")[decisions[5]]
    assert exe.flags[route+"_first_clear"] and exe.flags[route+"_second_clear"]
    assert ("穹篇", "澪篇")[decisions[5]]+"第二封完" in bus.lines[-1]
    choices = (("lemon_window", "lemon_detour"), ("ferry_recorded", "ferry_private"))
    assert exe.flags[choices[decisions[5]][decisions[6]]]
    assert sum(bool(exe.flags.get(k)) for pair in choices for k in pair) == 1
    assert exe.flags[("boat_seen", "phones_seen")[decisions[5]]]
    assert ("mio_route" if route == "sora" else "sora_route") not in exe.flags
    for index, pair in enumerate([("told_sora", "trusted_mio"), ("share_ear", "sang_together"),
                                   ("kept_paper", "carried_bucket"), ("fresh_tape", "private_copy"),
                                   ("headphones_only", "tapped_back")]):
        assert exe.flags[pair[decisions[index]]]
        assert pair[1-decisions[index]] not in exe.flags
    assert 10 <= len(bus.changes) <= 13
    for previous, current in zip(bus.changes, bus.changes[1:]):
        assert current[0] - previous[0] >= 10
    return len(bus.lines), sum(map(len, bus.lines))


def test_all_paths():
    for decisions in product((0, 1), repeat=7):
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
    assert seen == 7 and game.events.ended and exe.flags["common_clear"]


def test_assets():
    cmds, _ = parse(SCRIPT, debug=False)
    root = Path("resources")
    characters = json.loads((root / "data/characters.json").read_text(encoding="utf8"))["characters"]
    portraits = {(c["script_name"], pose): root / path for c in characters.values()
                 for pose, path in c.get("portraits", {}).items()}
    for cmd in cmds:
        if isinstance(cmd, ShowCommand):
            fallback = root / "images" / f"{cmd.char}-{cmd.pose}.png"
            assert portraits.get((cmd.char, cmd.pose), fallback).is_file()
        if isinstance(cmd, DialogueCommand) and cmd.pose:
            assert portraits[cmd.pose].is_file()
        if isinstance(cmd, SceneCommand):
            assert (root / "images" / f"{cmd.scene_id}.png").is_file()
        if isinstance(cmd, BGMCommand) and cmd.track != "静默":
            assert (root / "bgm" / f"{cmd.track}.mp3").is_file()
        if isinstance(cmd, SoundCommand):
            assert (root / "se" / f"{cmd.clip}.wav").is_file()


def test_door_stereo_cues():
    import array
    import wave
    import sys
    levels = {}
    for name in ("door_out", "door_latch", "door_steps", "door_sync"):
        with wave.open(f"resources/se/{name}.wav") as clip:
            assert (clip.getnchannels(), clip.getsampwidth(), clip.getframerate()) == (2, 2, 32000)
            samples = array.array("h", clip.readframes(clip.getnframes()))
            if sys.byteorder != "little":
                samples.byteswap()
            levels[name] = [max(map(abs, samples[i::2])) for i in (0, 1)]
    left, right = levels["door_out"]
    assert right > 4*left > 0
    for name in ("door_latch", "door_steps"):
        left, right = levels[name]
        assert left > 4*right > 0
    assert min(levels["door_sync"]) > 5000
