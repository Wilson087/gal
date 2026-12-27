"""32 条共通线在第三次选择反选后，应与直接走目标路径完全一致。"""
from copy import deepcopy
from itertools import product
from types import SimpleNamespace

from tests.test_common import Recorder, SCRIPT, ScriptExecutor


class Stage(Recorder):
    def __init__(self):
        super().__init__()
        self.frames = []
        self.scene = self.track = ""

    def emit(self, event, **data):
        super().emit(event, **data)
        if event == "scene_start":
            self.scene = data["scene_id"]
        if event == "audio:bgm":
            self.track = data["track"]
        if event == "dialogue":
            self.frames.append((self.scene, self.track, self.positions.copy(), data["speaker"], data["text"]))


def run(path, checkpoint=None):
    game = SimpleNamespace(events=Stage(), config=SimpleNamespace(debug=False))
    exe = game.script_executor = ScriptExecutor(game)
    exe.load(SCRIPT)
    n = 0
    third = None
    if checkpoint:
        identity, flags, game.events = deepcopy(checkpoint)
        exe.resume_at(exe.resolve_checkpoint(identity["index"], identity), flags)
        n = 2
    else:
        exe.start()
    for _ in range(4000):
        exe.update()
        if exe.waiting_choice:
            if n == 5:
                break
            if n == 2:
                third = (exe.identity(exe.checkpoint), exe.flags.copy(), deepcopy(game.events))
            exe.on_choice_selected(path[n])
            n += 1
        elif exe.checkpoint is not None:
            exe.on_dialogue_next()
    assert n == 5 and exe.waiting_choice
    return (exe.flags, game.events.frames), third


def test_all_third_reselections():
    paths = {p: run(p) for p in product(range(2), repeat=5)}
    counts = [0, 0]
    for path, (_, checkpoint) in paths.items():
        target = (*path[:2], 1-path[2], *path[3:])
        restored, _ = run(target, checkpoint)
        assert restored == paths[target][0]
        text = [frame[-1] for frame in restored[1]]
        paper = any("那封信我写了两遍" in line for line in text)
        bucket = any("昨晚我把它写完了" in line for line in text)
        assert paper == (target[0] == 0 and target[2] == 0)
        assert bucket == (target[1] == 1 and target[2] == 1)
        counts[0] += paper
        counts[1] += bucket
    assert counts == [8, 8]
