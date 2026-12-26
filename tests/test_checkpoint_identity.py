"""只在临时剧本上模拟改版。"""
from pathlib import Path
from types import SimpleNamespace
import pytest
import tests._mocks
from src.script.executor import ScriptExecutor

SCRIPT = """@choice meeting
"同名": jump one
"同名": jump two
@label one
"好"
@label two
"好"
@end
"""


def test_revision_identity(tmp_path):
    path = tmp_path / "scene.ws"
    exe = ScriptExecutor(SimpleNamespace(config=SimpleNamespace(debug=False)))

    def load(source):
        path.write_text(source, encoding="utf8")
        exe.load(str(path))

    load(SCRIPT)
    key = exe.identity(0)
    load('"前情"\n' + SCRIPT)
    assert exe.resolve_checkpoint(0, key) == 1
    for source in (SCRIPT.replace("jump one", "jump two"),
                   SCRIPT.replace("@label two", "@label gone"),
                   SCRIPT.replace("jump one", "jump temp").replace("jump two", "jump one").replace("jump temp", "jump two")):
        load(source)
        with pytest.raises(ValueError):
            exe.resolve_checkpoint(0, key)
    with pytest.raises(ValueError, match="重复选择"):
        load(SCRIPT + '@choice meeting\n"继续": jump one\n')


def test_performance_metadata_preserves_existing_v3(tmp_path):
    path = tmp_path / "scene.ws"
    exe = ScriptExecutor(SimpleNamespace(config=SimpleNamespace(debug=False)))
    original = Path("resources/scripts/common.ws").read_text(encoding="utf8")
    import re
    path.write_text(re.sub(r" \[(take|cue):[^\]]+\]", "", original), encoding="utf8")
    exe.load(str(path))
    old = exe.identity(next(i for i in range(len(exe._commands)) if exe.can_resume(i)))
    path.write_text(original, encoding="utf8")
    exe.load(str(path))
    assert exe.resolve_checkpoint(old["index"], old) == old["index"]
