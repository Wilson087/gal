"""只在临时剧本上模拟改版。"""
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
