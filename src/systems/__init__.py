"""单独解析文本资源时无需启动 pyglet。"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .resource import ResourceManager

__all__ = ["ResourceManager"]


def __getattr__(name: str) -> type["ResourceManager"]:
    if name == "ResourceManager":
        from .resource import ResourceManager
        return ResourceManager
    raise AttributeError(name)
