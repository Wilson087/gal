"""用真实 Windows 字体度量检查中文换行，独立于测试套件的 pyglet 模拟对象。"""
from pathlib import Path
import subprocess
import sys
import textwrap
import unittest


@unittest.skipUnless(sys.platform == "win32", "需要 Windows 微软雅黑和 OpenGL")
def test_chinese_dialogue_wraps_across_dpi_changes():
    code = """
        import sys
        sys.path.insert(0, "src")
        import pyglet
        from graphics.typography import resize_text, _widths
        from graphics.ui import DialogBox, BacklogViewer
        from systems.files import ResourceFiles
        from ui import load_extension
        from pathlib import Path
        from script.commands import DialogueCommand
        from script.parser import parse

        window = pyglet.window.Window(visible=False)
        resize_text(1)
        args = (pyglet.graphics.Batch(), pyglet.graphics.Group(), 1280, 720)
        box = DialogBox(*args, font_name="Microsoft YaHei")
        box.configure(ResourceFiles("resources"), "ui/dialogue.json", None)
        history = BacklogViewer(*args, font_name="Microsoft YaHei")
        history.configure(ResourceFiles("resources"), "ui/backlog.json", load_extension(Path("components/spring.py")))
        commands, _ = parse("resources/scripts/common.ws", debug=False)
        lines = [cmd.text for cmd in commands if isinstance(cmd, DialogueCommand)]
        sample = next(t for t in lines if "第三次把话筒" in t)
        box.show_text("", sample)
        for scale in (1, 2.25, 1):
            resize_text(scale)
            # 从真实渲染器取正文，测量字形像素而非声明的逻辑尺寸。
            order = box.ui.nodes.index(box.ui.by_id["body"])
            body = box.ui.renderer._cache[order][0][1]
            box.show_text("", sample)
            for _ in sample:
                box.update(1 / 60)
                assert body.content_width <= body.width
            assert body.text == sample
            for line in lines:
                box.show_text("", line)
                box.finish()
                assert body.text == line, line
                assert body.content_width <= body.width, line
                assert body.content_height <= 75 * scale, line
            history.show([{"speaker": "", "text": sample * 4}, {"speaker": "穹", "text": sample}])
            for cell in history.view.rows:
                text = next(child for child in cell.children if child.bindings.get("text") == "text")
                row = history.ui.renderer._cache[history.ui.nodes.index(text)][0][1]
                assert row.content_width <= row.width
                assert row.content_height <= (cell.bounds.height - 17) * scale
            args[0].draw()
            history.hide()
            assert row not in _widths
        sample = next(line for line in lines if "我低头看着我们三个人" in line)
        history.show([{"speaker": "", "text": sample}])
        assert not history.view.items[0]["text"].endswith(chr(10)+"。")
        history.hide()
        box.reset()
        assert body not in _widths
        window.close()
    """
    subprocess.run([sys.executable, "-c", textwrap.dedent(code)], check=True,
                   cwd=Path(__file__).resolve().parents[1], timeout=60)
