"""用帧缓冲像素生成字形，UI 坐标仍使用设计分辨率。"""
from __future__ import annotations

from weakref import WeakKeyDictionary

import pyglet.text

_widths: WeakKeyDictionary[pyglet.text.Label, int | None] = WeakKeyDictionary()
_dpi = 96
_program = None


class _ScaledLabel(pyglet.text.Label):
    def delete(self) -> None:
        # 删除 GPU 对象后，Python 仍可能持有标签。切换 DPI 时不能重建这些文字。
        _widths.pop(self, None)
        super().delete()


def resize_text(scale: float) -> None:
    """在窗口上下文就绪后调用。只缩放字形局部坐标，锚点和点击区域不变。"""
    global _dpi, _program
    dpi = max(96, round(96 * scale))
    if _program is not None and dpi == _dpi:
        return
    if _program is None:
        from pyglet.text.layout import layout_fragment_source, layout_vertex_source
        # 沿用 pyglet 的纹理和颜色管线，避免维护独立的字形着色器。
        marker = "vec4(position + view_translation + v_anchor, 1.0)"
        if marker not in layout_vertex_source:
            return
        vertex = layout_vertex_source.replace(
            "void main()", "uniform float pixel_scale;\nvoid main()"
        ).replace(marker, "vec4((position + view_translation + v_anchor) / pixel_scale, 1.0)")
        context = pyglet.gl.current_context
        if context is None:
            raise RuntimeError("字体缩放需要活动的 OpenGL 上下文")
        _program = context.create_program(
            (vertex, "vertex"), (layout_fragment_source, "fragment"))
    _dpi = dpi
    _program["pixel_scale"] = dpi / 96
    for label, width in list(_widths.items()):
        label.begin_update()
        if width is not None:
            label.width = round(width * dpi / 96)
        label.dpi = dpi
        label.end_update()


def label(text: str, *, width: int | None = None, **style) -> pyglet.text.Label:
    if _program is None:
        item = pyglet.text.Label(text, width=width, **style)
    else:
        item = _ScaledLabel(text, width=None if width is None else round(width * _dpi / 96),
                            dpi=_dpi, program=_program, **style)
        _widths[item] = width
    # pyglet 默认按单词断行，没有空格的中文会被当成一个超长单词。
    if width is not None and style.get("multiline"):
        item.set_style("wrap", "char")
    return item


def wrap_lines(text: str, width: float, font: str, size: float) -> list[str]:
    """用当前 DPI 字形前进宽度断行，避开中文行首标点及行末左括号。"""
    import pyglet
    from math import ceil
    face = pyglet.font.load(font, size, dpi=_dpi) if _program is not None else None
    limit = max(1., width-4)
    rows = []
    for paragraph in text.split("\n"):
        if not paragraph:
            rows.append("")
            continue
        widths = [float(ceil(size*96/72))] * len(paragraph)
        if face is not None:
            glyphs, _ = face.get_glyphs(paragraph)
            if len(glyphs) == len(paragraph):
                widths = [glyph.advance*96/_dpi for glyph in glyphs]
        start = 0
        while start < len(paragraph):
            end, used = start, 0.
            while end < len(paragraph) and used+widths[end] <= limit:
                used += widths[end]
                end += 1
            end = max(start+1, end)
            if end < len(paragraph):
                while end > start+1 and (paragraph[end] in "，。！？、；：」』）】…—,.!?…" or
                                         paragraph[end-1] in "「『（【"):
                    end -= 1
            rows.append(paragraph[start:end])
            start = end
    return rows
