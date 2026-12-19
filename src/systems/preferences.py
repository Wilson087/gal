"""玩家偏好独立于剧情存档，拖动时实时应用，退出面板时写盘。"""
import json
import logging
import math
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULTS = dict(master=1.0, bgm=1.0, voice=1.0, se=1.0, speed=60.0, overlay=0.55)


class Preferences:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.values = DEFAULTS.copy()
        self.fullscreen = False
        if path is None:
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return
            self.fullscreen = data.get("fullscreen") is True
            for key in self.values:
                value = data.get(key)
                lo, hi = (10, 200) if key == "speed" else (0, 1)
                if type(value) in (int, float) and lo <= value <= hi and math.isfinite(value):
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
            data = dict(self.values, fullscreen=self.fullscreen)
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            tmp.replace(self.path)
        except OSError:
            logger.warning("写入偏好失败", exc_info=True)
