"""只读游戏资源的目录入口，不依赖图形上下文或后台线程。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import TextIO


class ResourceFiles:
    def __init__(self, data_root: str | Path) -> None:
        self._data_root = Path(data_root).resolve()

    def config_path(self, path: str) -> str:
        """将旧配置中的 resources/ 前缀及根目录内的绝对路径转成资源相对路径。"""
        value = Path(path)
        if value.is_absolute():
            return value.resolve().relative_to(self._data_root).as_posix()
        if value.is_relative_to("resources"):
            return value.relative_to("resources").as_posix()
        return value.as_posix()

    def _resolve_path(self, relative_path: str) -> Path:
        """所有资源使用相同的根目录边界，包括符号链接的目标。"""
        path = Path(relative_path)
        if path.anchor or ".." in path.parts:
            raise ValueError(f"路径穿越禁止: {relative_path}")
        resolved = (self._data_root / path).resolve()
        if not resolved.is_relative_to(self._data_root):
            raise ValueError(f"路径穿越禁止: {relative_path} → {resolved}")
        if not resolved.is_file():
            raise FileNotFoundError(f"资源文件不存在: {resolved}")
        return resolved

    def read_bytes(self, path: str) -> bytes:
        return self._resolve_path(path).read_bytes()

    def open_text(self, path: str) -> TextIO:
        """保留文件名供剧本调试器定位，调用方用 with 关闭。"""
        return self._resolve_path(path).open("r", encoding="utf-8-sig")

    def read_text(self, path: str) -> str:
        with self.open_text(path) as stream:
            return stream.read()

    def read_json(self, path: str) -> dict[str, object]:
        data = json.loads(self.read_text(self.config_path(path)))
        if not isinstance(data, dict):
            raise ValueError(f"配置文件顶层必须是对象: {path}")
        return data
