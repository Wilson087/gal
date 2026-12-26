"""游戏项目描述，启动器和开发工具共用，不加载 pyglet。"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath


def relative_name(value: str) -> str:
    """项目文件统一使用可跨平台的资源相对路径。"""
    path = PureWindowsPath(value)
    if not path.parts or path.anchor or ".." in path.parts or ":" in value:
        raise ValueError(f"需要项目内的相对路径，收到 {value!r}")
    return path.as_posix()


@dataclass(frozen=True)
class Project:
    root: Path
    title: str
    subtitle: str
    entry: str
    backgrounds: tuple[str, ...]
    menu_sound: str
    preview_speaker: str
    preview_text: str
    packages: dict[str, tuple[str, ...]]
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

    @property
    def resources(self) -> Path:
        return self.root / "resources"

    @classmethod
    def load(cls, location: Path) -> Project:
        file = location / "game.toml" if location.is_dir() else location
        with file.open("rb") as stream:
            data = tomllib.load(stream)
        game = data.get("game")
        if not isinstance(game, dict):
            raise ValueError("项目缺少 [game] 配置")

        def text(key: str, default: str = "") -> str:
            value = game.get(key, default)
            if not isinstance(value, str):
                raise ValueError(f"game.{key} 必须是字符串")
            return value

        def paths(key: str, values: object) -> tuple[str, ...]:
            if not isinstance(values, list) or not all(isinstance(p, str) for p in values):
                raise ValueError(f"{key} 必须是路径列表")
            return tuple(relative_name(p) for p in values)

        ui = data.get("ui", {})
        if not isinstance(ui, dict) or set(ui) - {"title", "module", "settings", "slots", "confirm", "dialogue", "choices", "backlog", "music", "cg", "characters"}:
            raise ValueError("[ui] 只支持 title、settings、slots、confirm、dialogue、choices、backlog、music、cg、characters 和 module")
        if not all(isinstance(v, str) for v in ui.values()):
            raise ValueError("[ui] 的值必须是路径字符串")
        module = None
        root = file.resolve().parent
        if "module" in ui:
            module = (root / relative_name(ui["module"])).resolve()
            if (module.suffix != ".py" or not module.is_relative_to(root)
                    or module.is_relative_to((root / "resources").resolve())):
                raise ValueError("ui.module 必须是项目内、资源目录外的 Python 文件")
        packages = data.get("packages", {})
        if not isinstance(packages, dict):
            raise ValueError("[packages] 必须是包名与路径列表的映射")
        title = text("title").strip()
        if not title:
            raise ValueError("game.title 不能为空")
        return cls(
            root=root, ui_module=module,
            title_layout=relative_name(ui["title"]) if "title" in ui else None,
            settings_layout=relative_name(ui["settings"]) if "settings" in ui else None,
            slots_layout=relative_name(ui["slots"]) if "slots" in ui else None,
            confirm_layout=relative_name(ui["confirm"]) if "confirm" in ui else None,
            dialogue_layout=relative_name(ui["dialogue"]) if "dialogue" in ui else None,
            choices_layout=relative_name(ui["choices"]) if "choices" in ui else None,
            backlog_layout=relative_name(ui["backlog"]) if "backlog" in ui else None,
            music_layout=relative_name(ui["music"]) if "music" in ui else None,
            cg_layout=relative_name(ui["cg"]) if "cg" in ui else None,
            characters_layout=relative_name(ui["characters"]) if "characters" in ui else None,
            title=title, subtitle=text("subtitle"),
            entry=relative_name(text("entry", "common.ws")),
            backgrounds=paths("game.backgrounds", game.get("backgrounds", ["images/bg/title.png"])),
            menu_sound=text("menu_sound"),
            preview_speaker=text("preview_speaker", "旁白"),
            preview_text=text("preview_text", "在这里预览对白文字与背景的显示效果。"),
            packages={name: paths(name, values) for name, values in packages.items()},
        )
