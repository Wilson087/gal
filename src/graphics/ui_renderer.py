"""将 UI 的左上角逻辑坐标转换为 pyglet 坐标，复用稳定的 Batch 对象。"""
from __future__ import annotations

from typing import TYPE_CHECKING

import pyglet.shapes as shapes
import pyglet.sprite
from pyglet.graphics import Batch, Group
from pyglet.text import Label

from ui import Ellipse, Fill, Line, Picture, Polygon, Primitive, Rect, Text
from .typography import label

if TYPE_CHECKING:
    from systems.resource import ResourceManager

type Drawable = shapes.ShapeBase | Label | pyglet.sprite.Sprite


class PygletRenderer:
    def __init__(self, batch: Batch, group: Group, height: int, resources: ResourceManager | None):
        self.batch, self.group, self.height = batch, group, height
        self.resources = resources
        self._clips: dict[int, Rect] = {}
        self._cache: dict[int, list[tuple[Primitive, Drawable | None]]] = {}

    def clear(self) -> None:
        for entries in self._cache.values():
            for _, obj in entries:
                if obj is not None:
                    obj.delete()
        self._cache.clear()
        self._clips.clear()

    def sync(self, order: int, primitives: tuple[Primitive, ...], clip: Rect | None = None) -> None:
        entries = self._cache.setdefault(order, [])
        if self._clips.get(order) != clip:
            for _, drawable in entries:
                if drawable is not None:
                    drawable.delete()
            entries.clear()
        if primitives and clip is not None:
            self._clips[order] = clip
        else:
            self._clips.pop(order, None)
        while len(entries) > len(primitives):
            _, obj = entries.pop()
            if obj is not None:
                obj.delete()
        if not primitives:
            self._cache.pop(order, None)
            return
        for i, desc in enumerate(primitives):
            if i < len(entries):
                old, obj = entries[i]
                if desc == old:
                    continue
                if obj is not None:
                    if self._update(obj, old, desc):
                        entries[i] = (desc, obj)
                        continue
                    obj.delete()
            if clip is None:
                parent = Group(order=order, parent=self.group)
            else:
                from .clipping import ClipGroup
                parent = ClipGroup(order, self.group, clip, self.height)
            group = Group(order=i, parent=parent)
            entry = (desc, self._create(group, desc))
            if i < len(entries):
                entries[i] = entry
            else:
                entries.append(entry)

    def _create(self, group: Group, desc: Primitive) -> Drawable | None:
        if isinstance(desc, Text):
            return label(desc.text, x=desc.x, y=self.height-desc.y,
                         font_name=desc.font, font_size=desc.size,
                         weight="bold" if desc.bold else "normal",
                         anchor_x=desc.align, anchor_y="top" if desc.width else "center",
                         width=desc.width, multiline=desc.width is not None,
                         color=(*desc.color, desc.opacity),
                         batch=self.batch, group=group)
        if isinstance(desc, Ellipse):
            shape = shapes.Ellipse(desc.x, self.height-desc.y, desc.rx, desc.ry,
                                   color=(*desc.color, desc.opacity), batch=self.batch, group=group)
            shape.rotation = desc.rotation
            return shape
        if isinstance(desc, Line):
            x, y = desc.start
            x2, y2 = desc.end
            return shapes.Line(x, self.height-y, x2, self.height-y2, thickness=desc.thickness,
                               color=desc.color, batch=self.batch, group=group)
        if isinstance(desc, Polygon):
            points = [(x, self.height-y) for x, y in desc.points]
            return shapes.Polygon(*points, color=desc.color, batch=self.batch, group=group)
        b = desc.rect
        y = self.height-b.y-b.height
        if isinstance(desc, Fill):
            rgba = (*desc.color, desc.opacity)
            if desc.radius:
                return shapes.RoundedRectangle(x=b.x, y=y, width=b.width, height=b.height,
                                               radius=desc.radius, segments=12, color=rgba,
                                               batch=self.batch, group=group)
            return shapes.Rectangle(x=b.x, y=y, width=b.width, height=b.height,
                                    color=rgba, batch=self.batch, group=group)
        if self.resources:
            for path in desc.paths:
                image = self.resources.get_image(path)
                if image is None:
                    continue
                scale = (max if desc.fit == "cover" else min)(b.width/image.width, b.height/image.height)
                sprite = pyglet.sprite.Sprite(image, x=b.x+(b.width-image.width*scale)/2,
                                              y=y+(b.height-image.height*scale)/2,
                                              batch=self.batch, group=group)
                sprite.scale = scale
                sprite.opacity = desc.opacity
                return sprite
        return None

    def _update(self, obj: Drawable, old: Primitive, new: Primitive) -> bool:
        if isinstance(old, Picture) and isinstance(new, Picture) and old.paths == new.paths:
            if not isinstance(obj, pyglet.sprite.Sprite):
                return False
            b, image = new.rect, obj.image
            if isinstance(image, pyglet.image.Animation):
                return False
            obj.scale = (max if new.fit == "cover" else min)(b.width/image.width, b.height/image.height)
            obj.x = b.x+(b.width-image.width*obj.scale)/2
            obj.y = self.height-b.y-(b.height+image.height*obj.scale)/2
            obj.opacity = new.opacity
            return True
        if isinstance(old, Polygon) and isinstance(new, Polygon) and old.points == new.points:
            obj.color = new.color
            return True
        if isinstance(old, Text) and isinstance(new, Text):
            if (old.font, old.size, old.align, old.bold, old.width) != (
                    new.font, new.size, new.align, new.bold, new.width):
                return False
            if old.text != new.text:
                if not isinstance(obj, Label):
                    return False
                obj.text = new.text
            x, y = new.x, self.height-new.y
        elif isinstance(old, Fill) and isinstance(new, Fill):
            if old.radius != new.radius:
                return False
            if (old.rect.width, old.rect.height) != (new.rect.width, new.rect.height):
                if not isinstance(obj, shapes.Rectangle):
                    return False
                obj.width, obj.height = new.rect.width, new.rect.height
            x, y = new.rect.x, self.height-new.rect.y-new.rect.height
        elif isinstance(old, Ellipse) and isinstance(new, Ellipse):
            if (old.rx, old.ry) != (new.rx, new.ry):
                return False
            obj.rotation = new.rotation
            x, y = new.x, self.height-new.y
        else:
            return False
        if obj.x != x:
            obj.x = x
        if obj.y != y:
            obj.y = y
        if (old.color, old.opacity) != (new.color, new.opacity):
            obj.color = (*new.color, new.opacity)
        return True
