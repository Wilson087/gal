"""
Visual Novel Engine V2.5 — 全局配置
=====================================
所有魔术字符串和可调参数的单一来源。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from project import Project

# ── 引擎常量 ──────────────────────────────────────────────

WINDOW_WIDTH: int = 1280
WINDOW_HEIGHT: int = 720
RESOURCE_ROOT: str = "resources"
DATA_ROOT: str = RESOURCE_ROOT
SAVE_PATH: str = "saves"
LOG_PATH: str = "logs"
DEFAULT_TITLE: str = "Visual Novel Engine V2.5"
TARGET_FPS: int = 60
MAX_SCRIPT_ADVANCE: int = 1000
MAX_SAVE_SLOTS: int = 100

# 鉴赏模式
GALLERY_DATA: str = "data/gallery.json"
MUSIC_DATA: str = "data/music.json"
CHARACTER_DATA: str = "data/characters.json"

# 脚本
SCRIPT_ROOT: str = "scripts"


# ── 应用配置 ──────────────────────────────────────────────

@dataclass
class AppConfig:
    """V2.5 引擎运行时配置。

    所有字段均有默认值，用户可在构造时覆盖。
    """

    width: int = WINDOW_WIDTH
    height: int = WINDOW_HEIGHT
    title: str = DEFAULT_TITLE
    debug: bool = False
    log_level: int = logging.INFO
    log_file: str | None = None
    resource_root: str = RESOURCE_ROOT
    save_path: str = SAVE_PATH
    gallery_data: str = GALLERY_DATA
    music_data: str = MUSIC_DATA
    character_data: str = CHARACTER_DATA
    script_root: str = SCRIPT_ROOT
    story_title: str = DEFAULT_TITLE
    story_subtitle: str = ""
    opening_script: str = "common.ws"
    title_backgrounds: tuple[str, ...] = ("images/bg/title.png",)
    menu_sound: str = ""
    preview_speaker: str = "旁白"
    preview_text: str = "在这里预览对白文字与背景的显示效果。"
    title_layout: str | None = None
    settings_layout: str | None = None
    slots_layout: str | None = None
    confirm_layout: str | None = None
    dialogue_layout: str | None = None
    choices_layout: str | None = None
    backlog_layout: str | None = None
    music_layout: str | None = None
    cg_layout: str | None = None
    characters_layout: str | None = None
    ui_module: Path | None = None

    @classmethod
    def from_project(cls, project: "Project") -> "AppConfig":
        return cls(
            title=project.title, story_title=project.title, story_subtitle=project.subtitle,
            resource_root=str(project.resources), save_path=str(project.root / "saves"),
            opening_script=project.entry, title_backgrounds=project.backgrounds,
            menu_sound=project.menu_sound, preview_speaker=project.preview_speaker,
            preview_text=project.preview_text,
            title_layout=project.title_layout, settings_layout=project.settings_layout,
            slots_layout=project.slots_layout, confirm_layout=project.confirm_layout,
            dialogue_layout=project.dialogue_layout, choices_layout=project.choices_layout,
            backlog_layout=project.backlog_layout, music_layout=project.music_layout,
            cg_layout=project.cg_layout, characters_layout=project.characters_layout,
            ui_module=project.ui_module,
        )
