"""功能键的动作和帮助文字。键盘示意图与运行时共用。"""
from __future__ import annotations
from typing import NamedTuple, TYPE_CHECKING

from pyglet.window import key
from .events import Event, GameState

if TYPE_CHECKING:
    from .game import Game


class Binding(NamedTuple):
    action: str
    title: str
    help: str


FUNCTIONS = {
    "F1": Binding("about", "关于", "查看游戏名称和引擎版本。"),
    "F2": Binding("save", "保存", "打开存档面板。Shift + F2 直接覆盖独立快速存档。"),
    "F3": Binding("load", "读取", "打开读档面板。Shift + F3 读取快速存档。"),
    "F4": Binding("title", "回标题", "确认后返回标题画面，未保存的进度会丢失。"),
    "F5": Binding("history", "回看", "查看最近的对话，也可以按 Page Up。"),
    "F6": Binding("auto", "自动", "开关自动播放。选项出现时等待你选择。"),
    "F7": Binding("skip", "跳过", "持续快进。仅跳已读时遇新句停止，遇选项总是停止。"),
    "F8": Binding("settings", "设置", "打开或关闭系统设置。"),
    "F9": Binding("replay", "重播", "重播本句的角色语音。没有配音时会显示提示。"),
    "F11": Binding("fullscreen", "全屏", "在全屏和窗口之间切换，也可以按 Alt + Enter。"),
}

HELP = {name: item.help for name, item in FUNCTIONS.items()}
HELP.update({
    "Esc": "取消或返回上一层。阅读时打开设置，右键也可以返回。",
    "Tab": "将焦点移到下一项，Shift + Tab 移到上一项。",
    "Ctrl": "按住快进，松开恢复。遵循仅跳已读设置，遇选项停止。",
    "Shift": "Shift + F2 快速保存，Shift + F3 快速读取，Shift + Tab 反向移动。",
    "Alt": "Alt + Enter 切换全屏，和 F11 功能相同。",
    "Enter": "显示整句、继续阅读或确认当前选择。",
    "Space": "显示整句、继续阅读或确认当前选择。",
    "PgUp": "打开对话回看。在回看中向前翻页。",
    "PgDn": "推进对白。在回看中向后翻页，到达最新一页后返回。",
    "↑": "在菜单和选项中上移，阅读时打开回看。",
    "↓": "在菜单和选项中下移。",
    "←": "焦点前移，也可以切换到上一个设置分页。",
    "→": "焦点后移，也可以切换到下一个设置分页。",
})

def dispatch(game: Game, symbol: int, modifiers: int) -> None:
    """让面板先消费按键，避免一次按键同时操作界面与剧情。"""
    ui = game.ui_manager
    binding = FUNCTIONS.get(key.symbol_string(symbol))
    action = binding.action if binding else ""
    shift = bool(modifiers & key.MOD_SHIFT)
    if action == "fullscreen" or (symbol in (key.ENTER, key.NUM_ENTER) and modifiers & key.MOD_ALT):
        ui.settings.toggle_fullscreen()
        return
    # 避免 Alt+F4 等系统组合键被当作普通功能键。
    if modifiers & key.MOD_ALT:
        return
    if symbol == key.ESCAPE:
        game.handle_escape()
        return
    if game.story_menu.mode:
        if action == "about" and game.story_menu.mode == "about":
            game.story_menu.close()
        elif symbol in (key.TAB, key.LEFT, key.UP, key.RIGHT, key.DOWN):
            previous = symbol in (key.LEFT, key.UP) or (symbol == key.TAB and shift)
            game.story_menu.navigate(-1 if previous else 1, game.state == GameState.NOVEL)
        elif symbol in (key.ENTER, key.SPACE, key.NUM_ENTER):
            game.story_menu.navigate(0, game.state == GameState.NOVEL)
        return
    if game.state in (GameState.CG_GALLERY, GameState.CHARACTER_VIEWER):
        gallery = game.cg_gallery if game.state == GameState.CG_GALLERY else game.character_viewer
        gallery.handle_key(symbol, shift)
        return
    if game.state == GameState.MUSIC_ROOM:
        game.music_room.handle_key(symbol, shift)
        return
    if action == "about" and game.state in (GameState.TITLE, GameState.NOVEL):
        game.story_menu.show("about", message=f"{game.config.story_title}    /    Visual Novel Engine  V2.5")
        return
    if ui.settings.visible:
        if action == "settings":
            ui.settings.hide()
        elif symbol in (key.TAB, key.LEFT, key.RIGHT, key.UP, key.DOWN):
            previous = symbol in (key.LEFT, key.UP) or (symbol == key.TAB and shift)
            ui.settings.select_page(ui.settings.page + (-1 if previous else 1))
        return
    if ui.backlog.visible:
        if action == "history":
            ui.backlog.hide()
        elif symbol in (key.LEFT, key.RIGHT):
            ui.backlog.locate(-1 if symbol == key.LEFT else 1)
        elif symbol in (key.ENTER, key.NUM_ENTER):
            ui.backlog.confirm_preview()
        elif symbol in (key.HOME, key.END):
            ui.backlog.jump(symbol == key.END)
        elif symbol in (key.PAGEUP, key.PAGEDOWN):
            ui.backlog.page(1 if symbol == key.PAGEUP else -1)
        else:
            game.events.emit(Event.KEY_PRESS, symbol=symbol, modifiers=modifiers)
        return
    if action == "settings":
        if game.state == GameState.NOVEL:
            game.fast_forward = False
            ui.show_story_settings()
        elif game.state == GameState.TITLE:
            game.main_menu.hide()
            ui.settings.show()
        return
    if action in ("save", "load"):
        game.open_story_menu(("quick_" if shift else "") + action)
        return
    if game.state == GameState.NOVEL:
        if action == "title":
            game.open_story_menu("title")
            return
        if symbol in (key.LCTRL, key.RCTRL):
            if ui.dialog.visible and not ui.choice.visible:
                game.start_skip(held=True)
            return
        if action == "history" or symbol == key.PAGEUP:
            if ui.dialog.visible:
                game.fast_forward = False
                ui.backlog.show(ui.dialog.history_with_current())
            return
        if action == "replay":
            game.replay_voice()
            return
        if action in ("auto", "skip"):
            if ui.dialog.visible and not ui.choice.visible:
                if action == "auto":
                    game.fast_forward = False
                    ui.dialog.toggle_auto()
                    game.notify("自动播放已开启" if ui.dialog.auto else "自动播放已关闭")
                elif game.fast_forward:
                    game.fast_forward = False
                    game.notify("已停止快进")
                else:
                    game.start_skip(held=False)
            return
        if symbol == key.PAGEDOWN:
            if ui.choice.visible:
                return
            symbol = key.ENTER
        if symbol in (key.ENTER, key.SPACE) and game.fast_forward:
            game.fast_forward = False
            return
    if symbol == key.NUM_ENTER:
        symbol = key.ENTER
    if game.state == GameState.TITLE or ui.choice.visible:
        if symbol == key.TAB:
            symbol = key.UP if shift else key.DOWN
        elif symbol in (key.LEFT, key.RIGHT):
            symbol = key.UP if symbol == key.LEFT else key.DOWN
    game.events.emit(Event.KEY_PRESS, symbol=symbol, modifiers=modifiers)
