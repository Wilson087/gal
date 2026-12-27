"""
Script Executor — 生成器驱动的脚本执行器
==========================================
推进命令队列，处理跳转、分支、阻塞等待。
"""

from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any, Generator

from config import MAX_SCRIPT_ADVANCE
from systems.files import ResourceFiles
from .commands import (
    ChoiceCommand,
    ContinueCommand,
    Command,
    DialogueCommand,
    EndCommand,
    IfCommand,
    JumpCommand,
    LabelCommand,
)
from .parser import parse

if TYPE_CHECKING:
    from core import Game


logger = logging.getLogger(__name__)


class ScriptExecutor:
    """脚本执行器 —— 管理命令队列与当前协程。

    通过 `update()` 驱动，支持跳转、条件分支、选项等待。
    """

    def __init__(self, game: Game, *, resources: ResourceFiles | None = None) -> None:
        self._resources = resources
        self._game: Game = game
        self._commands: list[Command] = []
        self.filepath = ""
        self._revision = self._flow = ""
        self._choices: dict[str, int] = {}
        self._dialogue_ids: dict[int, str] = {}
        self._predecessor: tuple[int, str, str] | None = None
        self._pc: int = 0
        self._labels: dict[str, int] = {}
        self._current: Generator[None, None, None] | None = None
        self.running: bool = False
        self._max_advance: int = MAX_SCRIPT_ADVANCE

        # 运行时标志
        self._flags: dict[str, bool] = {}
        # 等待对话点击 / 选项确认
        self._waiting_dialogue: bool = False
        self._waiting_choice: bool = False

    # ── 加载 ──────────────────────────────────────────────

    def load(self, filepath: str) -> None:
        """解析脚本文件并建立标签映射。

        Args:
            filepath: 运行时相对 script_root 的路径，独立执行时为磁盘路径。

        Raises:
            FileNotFoundError: 文件不存在。
        """
        if self.running:
            logger.warning("加载新脚本时将中止正在执行的脚本: %s", filepath)
        # 发布模式只运行剧本指令，调试字节码由 AppConfig.debug 显式开启。
        script = Path(filepath)
        if self._resources is not None:
            if script.anchor or ".." in script.parts:
                raise ValueError(f"剧本路径必须在剧本目录内: {filepath}")
            script = Path(self._resources.config_path(self._game.config.script_root)) / script
        self._commands, self._debugger = parse(
            script.as_posix(), debug=self._game.config.debug is True, resources=self._resources,
        )
        self.filepath = Path(filepath).as_posix()
        self._waiting_choice = False
        self._labels.clear()
        self._pc = 0
        self.running = False
        self._current = None
        self._flags.clear()
        self._waiting_dialogue = False

        self._choices.clear()
        for idx, cmd in enumerate(self._commands):
            if isinstance(cmd, LabelCommand):
                if cmd.label in self._labels:
                    raise ValueError(f"重复标签 {cmd.label}")
                self._labels[cmd.label] = idx
            elif isinstance(cmd, ChoiceCommand) and cmd.choice_id:
                if cmd.choice_id in self._choices:
                    raise ValueError(f"重复选择编号 {cmd.choice_id}")
                self._choices[cmd.choice_id] = idx

        # 语义版本忽略注释与空行。流程版本允许补写对白，但不允许流程或舞台指令改变。
        def digest(commands: list[Command]) -> str:
            # 非流程的音效变体与演出提示不改变既有 v3 节点身份。
            records = [(type(c).__name__, {k: v for k, v in vars(c).items() if k not in ("cue", "take", "marks", "fade")})
                       for c in commands]
            return hashlib.sha256(json.dumps(records, sort_keys=True).encode()).hexdigest()

        self._revision = digest(self._commands)
        self._flow = digest([c for c in self._commands if not isinstance(c, DialogueCommand)])
        # 续章只允许将旧结束符换成跳转，并在文件尾追加正文。重建旧命令序列
        # 后严格核对两份指纹，不能借此接受正文或原分支已经改变的旧档。
        self._predecessor = None
        links = {i: self._labels.get(c.label, -1) for i, c in enumerate(self._commands)
                 if isinstance(c, ContinueCommand)}
        if links:
            cutoff = min(links.values())
            if cutoff <= max(links):
                raise ValueError("续章标签缺失或不在追加区")
            old = [EndCommand() if i in links else c for i, c in enumerate(self._commands[:cutoff])]
            self._predecessor = (cutoff, digest(old), digest([c for c in old if not isinstance(c, DialogueCommand)]))
        self._dialogue_ids.clear()
        counts: dict[str, int] = {}
        label = ""
        for i, command in enumerate(self._commands):
            if isinstance(command, LabelCommand):
                label = command.label
            if isinstance(command, DialogueCommand):
                # 未改动的前篇沿用原指纹，玩家无需重新读完共通线。
                revision = self._revision
                if self._predecessor and i < self._predecessor[0]:
                    revision = self._predecessor[1]
                key = json.dumps([self.filepath, revision, label, command.speaker, command.text])
                counts[key] = counts.get(key, 0)+1
                self._dialogue_ids[i] = hashlib.sha256(f"{key}/{counts[key]}".encode()).hexdigest()

        logger.debug(
            "脚本已加载: %s (%d 命令, %d 标签)",
            filepath, len(self._commands), len(self._labels),
        )

    @property
    def dialogue_id(self) -> str:
        return self._dialogue_ids.get(self._pc, "")

    def start(self) -> None:
        """开始 / 重新开始执行脚本。"""
        self._pc = 0
        self.running = True
        self._current = None
        self._waiting_dialogue = False
        self._waiting_choice = False
        self._debugger(self._flags)
        logger.debug("脚本开始执行")

    # ── 每帧驱动 ──────────────────────────────────────────

    @property
    def waiting_choice(self) -> bool:
        return self._waiting_choice

    @property
    def checkpoint(self) -> int | None:
        if self.running and (self._waiting_dialogue or self._waiting_choice):
            return self._pc
        return None

    def can_resume(self, index: int) -> bool:
        return 0 <= index < len(self._commands) and isinstance(
            self._commands[index], (DialogueCommand, ChoiceCommand))

    def identity(self, index: int) -> dict[str, object]:
        if not self.can_resume(index):
            raise ValueError("无效存档节点")
        command = self._commands[index]
        result: dict[str, object] = dict(script=self.filepath, revision=self._revision,
                                        flow=self._flow, index=index, kind="dialogue")
        if isinstance(command, ChoiceCommand):
            options = []
            for _, action, target in command.choices:
                if target not in self._labels:
                    raise ValueError(f"选择目标不存在 {target}")
                options.append(dict(id=target, action=action, target=target))
            result.update(kind="choice", choice_id=command.choice_id, options=options)
        return result

    def resolve_checkpoint(self, index: int, saved: object) -> int:
        """同版必须严格匹配。仅流程未变、编号唯一的选择可跨对白修订重定位。"""
        if not isinstance(saved, dict) or saved.get("index") != index:
            raise ValueError("存档位置与节点不符")
        if self._predecessor:
            cutoff, revision, flow = self._predecessor
            if index < cutoff and saved.get("revision") == revision:
                if saved == dict(self.identity(index), revision=revision, flow=flow):
                    return index
                raise ValueError("旧版续章检查点不匹配")
        if saved.get("revision") == self._revision:
            if saved == self.identity(index):
                return index
        elif (isinstance(saved.get("revision"), str) and len(saved["revision"]) == 64
              and isinstance(saved.get("choice_id"), str) and saved["choice_id"] in self._choices):
            new_index = self._choices[saved["choice_id"]]
            if dict(saved, revision=self._revision, index=new_index) == self.identity(new_index):
                return new_index
        raise ValueError("剧本版本或选择结构不兼容")

    def resume_at(self, index: int, flags: dict[str, bool]) -> None:
        if not self.can_resume(index):
            raise ValueError("存档位置不是对白或选项")
        self._flags.update(flags)
        self.start()
        self._pc = index
        # 生成器无法从任意位置恢复，读档后仅继续普通剧本执行。
        from .script_debug import DummyDebugger
        self._debugger = DummyDebugger()

    def update(self) -> None:
        """每帧调用，推进非阻塞指令，驱动当前协程。

        最多连续执行 `_max_advance` 条非阻塞指令，
        遇到阻塞指令或协程时停止等待下一帧。
        """
        if not self.running:
            return

        # ── 驱动当前协程（如有） ───────────────────────────
        if self._current is not None:
            try:
                next(self._current)
            except StopIteration:
                self._current = None
                self._pc += 1
            except Exception:
                logger.error("协程执行异常", exc_info=True)
                self.running = False
            return  # 协程未完成 → 下一帧继续

        # ── 推进非阻塞指令 ────────────────────────────────
        advance_count = 0
        while self.running and self._pc < len(self._commands):
            advance_count += 1
            if advance_count > self._max_advance:
                logger.error(
                    "脚本执行超过 %d 条连续指令，强制停止（可能死循环）",
                    self._max_advance,
                )
                self.running = False
                return

            cmd = self._commands[self._pc]

            # IfCommand —— 特殊处理：条件跳转
            if isinstance(cmd, IfCommand):
                self._handle_if(cmd)
                continue

            # JumpCommand —— 无条件跳转
            if isinstance(cmd, JumpCommand):
                self._handle_jump(cmd)
                continue

            # LabelCommand —— 跳过（仅标记）
            if isinstance(cmd, LabelCommand):
                # self._debugger.next()
                self._pc += 1
                continue

            # 旧调试器没有为 @end 生成调试指令。
            if isinstance(cmd, EndCommand):
                self.running = False
                self._game.events.emit("scene_end")
                return
            self._debugger.next()

            if cmd.blocking:
                # 阻塞命令：启动协程，等待下一帧
                try:
                    self._current = cmd.execute(self._game)
                except Exception:
                    logger.error("阻塞命令执行异常: %s", type(cmd).__name__, exc_info=True)
                    self.running = False
                return
            else:
                # 非阻塞命令：驱动协程到底
                # self._debugger.next()
                try:
                    gen = cmd.execute(self._game)
                    next(gen)
                except StopIteration:
                    pass
                except Exception:
                    logger.error("非阻塞命令执行异常: %s", type(cmd).__name__, exc_info=True)
                    self.running = False
                    return
                self._pc += 1

        # 脚本结束
        if self._pc >= len(self._commands):
            self.running = False
            self._game.events.emit("scene_end")
            logger.debug("脚本执行完毕")

    # ── 跳转 ──────────────────────────────────────────────

    def jump(self, label: str) -> None:
        """跳转到指定标签。

        Args:
            label: 目标标签名。若不存在则停止执行。
        """
        self._game.events.emit("jump", label=label)
        if label in self._labels:
            self._pc = self._labels[label]
            self._current = None
            logger.debug("跳转到: %s (pc=%d)", label, self._pc)
        else:
            logger.error("跳转标签不存在: %s", label)
            self.running = False

    # ── 对话回传 ──────────────────────────────────────────

    def on_dialogue_next(self, **kwargs: Any) -> None:
        """玩家点击推进对话时调用（由 DIALOGUE_NEXT 事件触发）。"""
        # self._debugger.next()
        self._waiting_dialogue = False

    # ── 选项回传 ──────────────────────────────────────────

    def on_choice_selected(self, index: int) -> None:
        """玩家选择了某选项后调用（由 UI 触发）。

        Args:
            index: 选择的选项索引（0-based）。
        """
        if not (0 <= self._pc < len(self._commands)):
            logger.warning("on_choice_selected 在无效 PC=%d 调用（命令数=%d）", self._pc, len(self._commands))
            return
        cmd = self._commands[self._pc]
        if not isinstance(cmd, ChoiceCommand):
            logger.warning("on_choice_selected 但当前命令不是 ChoiceCommand")
            return
        if 0 <= index < len(cmd.choices):
            _, _, label = cmd.choices[index]
            self._current = None
            self.jump(label)
        else:
            logger.error("选项索引无效: %d (共 %d 个选项)", index, len(cmd.choices))
        self._debugger.send(index)
        self._waiting_choice = False

    # ── 状态查询 ──────────────────────────────────────────

    @property
    def current_command(self) -> Command | None:
        """当前命令。"""
        if 0 <= self._pc < len(self._commands):
            return self._commands[self._pc]
        return None

    @property
    def flags(self) -> dict[str, bool]:
        """运行时标志字典。"""
        return self._flags

    # ── 内部 ──────────────────────────────────────────────

    def _handle_if(self, cmd: IfCommand) -> None:
        """处理 IfCommand：真 → 执行下一条；假 → 跳过下一条。"""
        self._debugger.next()
        flag_value = self._flags.get(cmd.name, False)
        self._debugger.send(flag_value)
        if not flag_value:
            # 假 → 跳过下一条（通常是 @jump）
            self._pc += 2
        else:
            # 真 → 正常执行下一条
            self._pc += 1

    def _handle_jump(self, cmd: JumpCommand) -> None:
        """处理 JumpCommand：无条件跳转。"""
        self._debugger.next()
        self.jump(cmd.label)
