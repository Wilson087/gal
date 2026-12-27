"""玩家偏好独立于剧情存档，拖动时实时应用，退出面板时写盘。"""
import json
import logging
import math
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULTS = dict(master=1.0, bgm=1.0, voice=1.0, se=1.0, speed=60.0, overlay=0.55,
                delay=1.4, skip_rate=10.5, opacity=236 / 255)
RANGES = {"speed": (10, 200), "delay": (.5, 5), "skip_rate": (3, 20), "opacity": (.4, 1)}


CONFIRMATIONS = {"save": True, "load": True, "quick_save": False, "quick_load": True,
                 "title": True, "quit": True, "reset": True}


class Preferences:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.values = DEFAULTS.copy()
        self.confirm = CONFIRMATIONS.copy()
        self.read_only_skip = False
        self.fullscreen = False
        if path is None:
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return
            self.read_only_skip = data.get("read_only_skip") is True
            self.fullscreen = data.get("fullscreen") is True
            confirm = data.get("confirm")
            if isinstance(confirm, dict):
                for key in self.confirm:
                    if type(confirm.get(key)) is bool:
                        self.confirm[key] = confirm[key]
            for key in self.values:
                value = data.get(key)
                lo, hi = RANGES.get(key, (0, 1))
                if (isinstance(value, (int, float)) and not isinstance(value, bool)
                        and lo <= value <= hi and math.isfinite(value)):
                    self.values[key] = float(value)
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            logger.warning("读取偏好失败，使用默认值", exc_info=True)

    def save(self) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            data = dict(self.values, read_only_skip=self.read_only_skip, fullscreen=self.fullscreen, confirm=self.confirm)
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            logger.warning("写入偏好失败", exc_info=True)
