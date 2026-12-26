"""将 UI 的嵌套裁剪结果映射到实际帧缓冲，包括窗口留边。"""
from pyglet import gl
from pyglet.graphics import Group

from ui import Rect

_scale = 1.
_left = _bottom = 0.


def set_canvas_transform(scale: float, left: float, bottom: float) -> None:
    global _scale, _left, _bottom
    _scale, _left, _bottom = scale, left, bottom


class ClipGroup(Group):
    def __init__(self, order: int, parent: Group, clip: Rect, height: int):
        super().__init__(order=order, parent=parent)
        self.clip = clip
        self.height = height

    def __eq__(self, other: object) -> bool:
        return (isinstance(other, ClipGroup) and self.clip == other.clip
                and self.height == other.height and super().__eq__(other))

    def __hash__(self) -> int:
        return hash((super().__hash__(), self.clip, self.height))

    def set_state(self) -> None:
        b = self.clip
        left = round(_left+b.x*_scale)
        right = round(_left+(b.x+b.width)*_scale)
        top = round(_bottom+(self.height-b.y)*_scale)
        bottom = round(_bottom+(self.height-b.y-b.height)*_scale)
        gl.glEnable(gl.GL_SCISSOR_TEST)
        gl.glScissor(left, bottom, right-left, top-bottom)

    def unset_state(self) -> None:
        gl.glDisable(gl.GL_SCISSOR_TEST)
