#!/usr/bin/env python3
"""
Visual Novel Engine V2.5 — 入口
================================
GameWindow（pyglet.window.Window）启动游戏主循环，驱动 Game 中枢。
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
import sys
from typing import Optional

import pyglet
from pyglet.window import key
from pyglet.window import mouse

from config import AppConfig
from project import Project
from core.events import Event
from core.game import Game
from core.shortcuts import dispatch
from graphics.typography import resize_text
from graphics.clipping import set_canvas_transform

logger = logging.getLogger("v2.5")


def _setup_logging(config: AppConfig) -> None:
    """按 AppConfig 配置标准 logging。

    Args:
        config: 应用配置，其 log_level / log_file 决定输出。
    """
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if config.log_file:
        handlers.append(logging.FileHandler(config.log_file, encoding="utf-8"))
    logging.basicConfig(
        level=config.log_level,
        format="[%(asctime)s] [%(levelname)-5s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=handlers,
        force=True,
    )


class GameWindow(pyglet.window.Window):  # type: ignore[misc]
    """V2.5 主窗口，继承 pyglet.window.Window。

    持有 Game 引擎实例，通过 pyglet.clock 以 60fps 驱动游戏循环。
    处理键盘 / 鼠标 / 焦点 / 全屏等 OS 窗口事件。
    """

    def __init__(self, config: AppConfig) -> None:
        super().__init__(
            width=config.width,
            height=config.height,
            caption=config.title,
            resizable=True,
            vsync=True,
        )
        self.set_minimum_size(640, 360)

        self._app_config: AppConfig = config
        self._game: Game = Game(config)
        self.on_resize(self.width, self.height)

        # 初始化所有子系统
        self._game.init_subsystems(window=self)

        # 60fps 游戏循环
        pyglet.clock.schedule_interval(self._game.update, 1.0 / 60.0)

        logger.info(
            "GameWindow 已创建: %dx%d, vsync=on, fps=60",
            config.width, config.height,
        )

    # ── 渲染 ──────────────────────────────────────────────

    def on_draw(self) -> None:
        """帧渲染。同时作为焦点恢复的检测点。

        焦点恢复检测原理：
            窗口失去焦点时，OS 停止向 pyglet 发送 draw 事件（窗口被隐藏
            或不再需要重绘）。焦点恢复后，OS 重新开始发送 draw 事件，
            因此 on_draw 的第一帧即为窗口重新激活的可靠信号。
        """
        if self._game.paused:
            self._game.paused = False
            logger.debug("Window reactivated — game resumed")

        self.clear()
        self._game.draw()

    # ── 输入 ──────────────────────────────────────────────

    def on_key_press(self, symbol: int, modifiers: int) -> None:
        dispatch(self._game, symbol, modifiers)

    def on_key_release(self, symbol: int, modifiers: int) -> None:
        if symbol in (key.LCTRL, key.RCTRL) and self._game.skip_held:
            self._game.fast_forward = False
            self._game.skip_held = False

    def on_mouse_press(
        self, x: int, y: int, button: int, modifiers: int
    ) -> None:
        """左键交互，右键与 Esc 共用返回行为。"""
        if button == mouse.LEFT:
            self._game.on_click(*self._logical_point(x, y))
        elif button == mouse.RIGHT:
            self._game.handle_escape()

    def on_mouse_scroll(
        self, x: int, y: int, scroll_x: float, scroll_y: float
    ) -> None:
        """鼠标滚轮 — 转发到 EventBus。"""
        x, y = self._logical_point(x, y)
        if self._game.story_menu.mode:
            self._game.story_menu.ui.scroll(x, self._app_config.height-y, scroll_y)
            return
        self._game.events.emit(
            "scroll", x=x, y=y, scroll_x=scroll_x, scroll_y=scroll_y
        )

    def on_mouse_motion(
        self, x: int, y: int, dx: int, dy: int
    ) -> None:
        """鼠标移动 — 按状态分发，不走 EventBus 避免每帧广播。"""
        self._game.handle_mouse_motion(*self._logical_point(x, y))

    def on_mouse_drag(
        self, x: int, y: int, dx: int, dy: int,
        buttons: int, modifiers: int,
    ) -> None:
        """鼠标拖动 — 按状态分发（用于设置面板滑块）。"""
        self._game.handle_mouse_drag(*self._logical_point(x, y), buttons, modifiers)

    def on_mouse_release(
        self, x: int, y: int, button: int, modifiers: int
    ) -> None:
        """鼠标释放 — 按状态分发（结束滑块拖动）。"""
        self._game.handle_mouse_release(*self._logical_point(x, y))

    # ── 焦点 ──────────────────────────────────────────────

    def on_deactivate(self) -> None:
        """窗口失去焦点 — 暂停游戏逻辑。"""
        self._game.ui_manager.settings.cancel_drag()
        self._game.ui_manager.backlog.ui.cancel_drag()
        self._game.ui_manager.dialog.ui.cancel_drag()
        self._game.ui_manager.choice.ui.cancel_drag()
        self._game.main_menu.ui.cancel_drag()
        self._game.music_room.cancel_drag()
        self._game.cg_gallery.ui.cancel_drag()
        self._game.character_viewer.ui.cancel_drag()
        self._game.story_menu.ui.cancel_drag()
        self._game.fast_forward = False
        self._game.skip_held = False
        self._game.paused = True
        logger.debug("Window deactivated — game paused")

    # ── 窗口事件 ──────────────────────────────────────────

    def on_resize(self, width: int, height: int) -> None:
        """窗口缩放 — 通知子系统。"""
        super().on_resize(width, height)
        if not hasattr(self, "_game") or not width or not height:
            return
        # 逻辑画布保持设计分辨率，宽高比不符时居中留边。
        w, h = self._app_config.width, self._app_config.height
        scale = min(width / w, height / h)
        fw, fh = self.get_framebuffer_size()
        pyglet.gl.glViewport(0, 0, max(1, fw), max(1, fh))
        pixel_scale = min(fw / w, fh / h)
        resize_text(pixel_scale)
        set_canvas_transform(pixel_scale, (fw-w*pixel_scale)/2, (fh-h*pixel_scale)/2)
        self._canvas_scale = scale
        self._canvas_origin = ((width - w * scale) / 2, (height - h * scale) / 2)
        left, bottom = (-offset / scale for offset in self._canvas_origin)
        self.projection = pyglet.math.Mat4.orthogonal_projection(
            left, left + width / scale, bottom, bottom + height / scale, -8192, 8192
        )
        self._game.events.emit(Event.RESIZE, width=width, height=height)

    def on_scale(self, scale: float, dpi: int) -> None:
        """移动到不同缩放比例的显示器时也更新字形。"""
        self.on_resize(*self.get_size())

    def _logical_point(self, x: int, y: int) -> tuple[int, int]:
        ox, oy = self._canvas_origin
        return round((x - ox) / self._canvas_scale), round((y - oy) / self._canvas_scale)

    def on_close(self) -> None:
        """窗口关闭 — 释放资源并安全退出。"""
        logger.info("Window closing — releasing resources")
        pyglet.clock.unschedule(self._game.update)
        self._game.shutdown()
        pyglet.app.exit()
        super().on_close()


# ── 入口 ──────────────────────────────────────────────────

def main() -> None:
    """V2.5 引擎主入口。"""
    parser = argparse.ArgumentParser(description="运行视觉小说项目")
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[1],
                        help="项目目录或 game.toml 路径")
    args = parser.parse_args()
    try:
        config = AppConfig.from_project(Project.load(args.project))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    _setup_logging(config)

    logger.info("Starting Visual Novel Engine V2.5")
    window = GameWindow(config)
    pyglet.app.run()
    logger.info("Engine shut down normally")


if __name__ == "__main__":
    main()
