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
        _program = pyglet.gl.current_context.create_program(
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
