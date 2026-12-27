"""
Script Parser — `.ws` 文件解析器
=================================
读取 .ws 文件，返回 List[Command]。
"""
from __future__ import annotations

import re
import logging
import unicodedata
from enum import Enum
from collections import deque
from contextlib import suppress
from pathlib import Path
from collections.abc import Generator, Iterable, Iterator
from typing import Any, NamedTuple, Optional, Self, Sequence, TextIO, overload, Protocol

from systems.files import ResourceFiles
from .commands import (
    BGMCommand,
    ChoiceCommand,
    ContinueCommand,
    Command,
    DialogueCommand,
    EndCommand,
    FlagCommand,
    HideCommand,
    IfCommand,
    JumpCommand,
    LabelCommand,
    SceneCommand,
    ShowCommand,
    SoundCommand,
)
from . import script_debug

logger = logging.getLogger(__name__)

class _Debugger(Protocol):

    def __call__(self, values: dict[str, Any]): ...
    
    def next(self) -> Any: ...

    def send(self, value: Any) -> Any: ...



def parse(filepath: str, *, debug: bool = True,
          resources: ResourceFiles | None = None) -> tuple[list[Command], _Debugger]:
    """游戏中使用资源相对路径。独立解析工具仍可传入普通文件路径。"""
    if resources is None:
        file = Path(filepath)
        resources = ResourceFiles(file.parent)
        resource_path = file.name
    else:
        resource_path = filepath
    try:
        with resources.open_text(resource_path) as f:
            p = Parser(f)
            cmds = [*p.parse()]
            # if not debug:
            #     return cmds, script_debug.DummyDebugger()
            # try:
            #     d = p.debug_builder.debugger()
            # except Exception:
            #     d = script_debug.DummyDebugger()
            # return cmds, d
            return cmds, script_debug.DummyDebugger()
    except FileNotFoundError:
        logger.error("脚本文件不存在: %s", filepath)
        raise

class PrimaryTokenType(Enum):
    LBRACKET = r"\["
    RBRACKET = r"\]"
    ESCAPE = r"\\(?:N\{[^}\n]*\}|x[0-9a-fA-F]{2}|u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|[0-7]{1,3}|.)"
    LBRACE = r"\{"
    RBRACE = r"\}"

    AT = "@"
    COLON = ":"

    SQUOTE = "'"
    DQUOTE = "\""

    LITERAL = r"\w+"
    
    BACKSLASH = r"\\"
    NEWLINE = r"\n"

    HASH = r"\#"
    SKIP = r"\s+?"

    OTHER = r"\S"

    @classmethod
    def pattern(cls) -> re.Pattern:
        return re.compile("|".join(f"(?P<{t.name}>{t.value})" for t in cls))

class TokenType(Enum):
    COMMAND = "COMMAND"

    COLON = "COLON"

    LITERAL = "LITERAL"
    STR = "STR"
    STR_END = "STR_END"
    TAG = "TAG"
    TAG_END = "TAG_END"
    MARK = "MARK"
    MARK_END = "MARK_END"
    ERROR = "ERROR"

    NEWLINE = "NEWLINE"

class Location(NamedTuple):
    srow: int
    scol: int

    erow: int
    ecol: int

class PrimaryToken(NamedTuple):
    type: PrimaryTokenType
    value: re.Match[str]
    row: int = 1

class Token(NamedTuple):
    type: TokenType
    value: str

    location: Location
    marks: tuple[tuple[int, str], ...] = ()

# 警告：这里用了3.12的语法，如果要向下兼容时需要修改

class PeekableIterator[T]:

    __slots__ = ("iterator", "current_value")

    iterator: Iterator[T]
    current_value: T

    def __init__(self, iterable: Iterable[T]) -> None:
        self.iterator = iter(iterable)

        with suppress(StopIteration):
            self.current_value = next(self.iterator)

    __MISSING = object()

    @overload
    def peek(self) -> T:...

    @overload
    def peek[DT](self, default: DT) -> T | DT:...

    def peek(self, default: object = __MISSING) -> object:
        if hasattr(self, "current_value"):
            return self.current_value
        elif default is not self.__MISSING:
            return default
        else:
            raise StopIteration
    
    def next(self) -> T:
        if hasattr(self, "current_value"):
            v = self.current_value
        else:
            raise StopIteration
        
        try:
            self.current_value = next(self.iterator)
        except StopIteration:
            del self.current_value

        return v
    
    def __iter__(self) -> Self:
        return self
    
    def __next__(self) -> T:
        return self.next()

class PrimaryLexer(PeekableIterator[PrimaryToken]):
    source: TextIO
    pattern: re.Pattern[str]

    def __init__(self, source: TextIO) -> None:
        self.pattern = PrimaryTokenType.pattern()
        self.source = source

        super().__init__(self.tokenize())

    def tokenize(self) -> Generator[PrimaryToken]:
        # 按物理行取词，避免分块边界截断转义和列号。
        for row, line in enumerate(self.source, 1):
            for match in self.pattern.finditer(line):
                assert match.lastgroup
                yield PrimaryToken(PrimaryTokenType[match.lastgroup], match, row)


class ScriptSyntaxError(ValueError):
    pass


class Lexer(PeekableIterator[Token]):
    """普通参数、引号正文和句中标记各自保留需要的分隔符。"""

    _escapes = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f",
                "v": "\v", "a": "\a"}

    def __init__(self, source: TextIO) -> None:
        self.filename = str(getattr(source, "name", "<memory>"))
        self._lexer = PrimaryLexer(source)
        super().__init__(self.tokenize())

    def _escape(self, raw: str, row: int, col: int) -> str:
        value = raw[1:]
        if value in self._escapes:
            return self._escapes[value]
        if value in "\\'\"[]{}":
            return value
        if value[0] in "01234567":
            return chr(int(value, 8))
        if value.startswith("N{"):
            return unicodedata.lookup(value[2:-1])
        if value[0] in "xuU":
            code = int(value[1:], 16)
            if 0xD800 <= code <= 0xDFFF:
                raise ValueError("无效 Unicode 码点")
            return chr(code)
        logger.warning("%s:%d:%d: 未知转义 %s，已保留原文", self.filename, row, col+1, raw)
        return raw

    def _pair(self, kind: PrimaryTokenType) -> bool:
        following = self._lexer.peek(None)
        if following is None or following.type != kind:
            return False
        self._lexer.next()
        return True

    def tokenize(self) -> Generator[Token]:
        P, T = PrimaryTokenType, TokenType
        quote = None
        mark = comment = False
        parts: list[str] = []
        start = end = (1, 0)
        pending = T.LITERAL

        def flush() -> Token:
            token = Token(pending, "".join(parts), Location(*start, *end))
            parts.clear()
            return token

        for piece in self._lexer:
            kind = piece.type
            raw = piece.value.group()
            row, col = piece.row, piece.value.start()
            if comment and kind != P.NEWLINE:
                continue
            comment = False
            boundary = None
            if kind == P.BACKSLASH:
                following = self._lexer.peek(None)
                if following and following.type == P.NEWLINE:
                    self._lexer.next()
                    continue
                boundary, raw = T.ERROR, "未完成的转义"
            elif kind == P.ESCAPE:
                try:
                    raw = self._escape(raw, row, col)
                except (ValueError, KeyError, OverflowError):
                    boundary, raw = T.ERROR, f"无效转义 {raw}"
            elif quote:
                if kind == quote:
                    boundary = T.STR_END
                    quote, mark = None, False
                elif not mark and kind == P.LBRACE and self._pair(kind):
                    boundary, raw, mark = T.MARK, "{{", True
                elif mark and kind == P.RBRACE and self._pair(kind):
                    boundary, raw, mark = T.MARK_END, "}}", False
            elif kind in (P.SQUOTE, P.DQUOTE):
                quote, boundary = kind, T.STR
            elif kind == P.AT:
                if parts:
                    yield flush()
                parts.append("")
                pending, start, end = T.COMMAND, (row, col), (row, col+1)
                continue
            elif kind in (P.SKIP, P.HASH):
                if parts:
                    yield flush()
                comment = kind == P.HASH
                continue
            elif kind == P.LBRACKET:
                boundary = T.TAG
            elif kind == P.RBRACKET:
                boundary = T.TAG_END
            elif kind == P.COLON:
                boundary = T.COLON
            elif kind == P.NEWLINE:
                boundary = T.NEWLINE

            last = piece.value.end() + int(boundary in (T.MARK, T.MARK_END))
            if boundary is not None:
                if parts:
                    yield flush()
                yield Token(boundary, raw, Location(row, col, row, last))
            else:
                if not parts:
                    start = row, col
                    pending = T.LITERAL
                parts.append(raw)
                end = row, last
        if parts:
            yield flush()


class Parser:
    def __init__(self, source: TextIO) -> None:
        self.source = source
        self._lexer = Lexer(source)
        self.filename = self._lexer.filename
        self.debug_builder = script_debug.Builder(self.filename)

    def _error(self, message: str, opening: Token | None = None) -> ScriptSyntaxError:
        token = opening or self._lexer.peek(None)
        if token is None:
            return ScriptSyntaxError(f"{self.filename}: 文件末尾：{message}")
        pos = token.location
        if token.type == TokenType.ERROR:
            message = token.value
        return ScriptSyntaxError(f"{self.filename}:{pos.srow}:{pos.scol+1}: {message}")

    def _expect(self, kind: TokenType, message: str, opening: Token | None = None) -> Token:
        token = self._lexer.peek(None)
        if not token or token.type != kind:
            raise self._error(message, opening)
        return self._lexer.next()

    @staticmethod
    def _is_literal(t: Token | None) -> bool:
        return t is not None and t.type in (TokenType.LITERAL, TokenType.STR)

    def _argument(self, message: str, *, dialogue: bool = False) -> Token:
        first = self._lexer.peek(None)
        if first is None or not self._is_literal(first):
            raise self._error(message)
        self._lexer.next()
        if first.type == TokenType.LITERAL:
            return first
        parts: list[str] = []
        marks: list[tuple[int, str]] = []
        offset = 0
        while (t := self._lexer.peek(None)) is not None:
            if t.type == TokenType.STR_END:
                self._lexer.next()
                span = Location(first.location.srow, first.location.scol, t.location.erow, t.location.ecol)
                return Token(TokenType.STR, "".join(parts), span, tuple(marks))
            if t.type == TokenType.MARK:
                self._lexer.next()
                name = self._expect(TokenType.LITERAL, "缺少演出标记名", t)
                if not re.fullmatch(r"[\w-]+", name.value):
                    raise self._error("无效演出标记名", name)
                self._expect(TokenType.MARK_END, "演出标记缺少 }}", t)
                if dialogue:
                    marks.append((offset, name.value))
                else:
                    parts.append("{{"+name.value+"}}")
            else:
                text = self._expect(TokenType.LITERAL, "字符串内容无效")
                parts.append(text.value)
                offset += len(text.value)
        raise self._error("字符串未闭合", first)

    def _tag(self) -> tuple[str, str]:
        start = self._expect(TokenType.TAG, "缺少 [")
        name = self._expect(TokenType.LITERAL, "缺少标签名")
        self._expect(TokenType.COLON, "标签缺少冒号")
        value = self._argument("缺少标签值")
        self._expect(TokenType.TAG_END, "标签未闭合，缺少 ]", start)
        if not value.value:
            raise self._error("标签值不能为空", start)
        return name.value, value.value

    def _optional_tag(self, name: str) -> str | None:
        t = self._lexer.peek(None)
        if not t or t.type != TokenType.TAG:
            return None
        tag, value = self._tag()
        if tag != name:
            raise self._error(f"此处需要 {name} 标签", t)
        return value

    def _scene(self) -> SceneCommand:
        c_t = self._lexer.next()
        t = self._argument("缺少场景id")
        self.debug_builder.append_command(
            script_debug.Command(t.value, c_l=c_t.location, p_l=t.location)
        )
        fade = .42
        raw = self._optional_tag("fade")
        if raw is not None:
            if not re.fullmatch(r"[0-9]+(?:[.][0-9]+)?", raw) or float(raw) > 30:
                raise self._error("转场时长应为 0 至 30 秒", t)
            fade = float(raw)
        return SceneCommand(scene_id=t.value, fade=fade)
    
    def _bgm(self) -> BGMCommand:
        c_t = self._lexer.next()
        t = self._argument("缺少背景音乐id")
        self.debug_builder.append_command(
            script_debug.Command(t.value, c_l=c_t.location, p_l=t.location)
        )
        return BGMCommand(
            track=t.value
        )

    def _show(self) -> ShowCommand:
        c_t = self._lexer.next()

        char = self._argument("缺少角色id")

        pose = self._argument("缺少角色姿态")

        t = self._lexer.peek(None)
        if not t or t.type != TokenType.LITERAL or t.value != "at":
            self.debug_builder.append_command(
                script_debug.Command((char.value, pose.value), c_l=c_t.location, p_l=(
                    char.location.srow, 
                    char.location.scol,
                    pose.location.erow,
                    pose.location.ecol
                ))
            )
            return ShowCommand(char=char.value, pose=pose.value, position="")
        self._lexer.next()
        
        position: list[str] = []
        erow = pose.location.erow
        ecol = pose.location.ecol
        while True:
            t = self._lexer.peek(None)
            if not self._is_literal(t):
                break
            part = self._argument("缺少站位")
            erow = part.location.erow
            ecol = part.location.ecol
            position.append(part.value)

        self.debug_builder.append_command(
            script_debug.Command((char.value, pose.value, " ".join(position)), c_l=c_t.location, p_l=(
                char.location.srow, 
                char.location.scol,
                erow,
                ecol
            ))
        )

        return ShowCommand(char=char.value, pose=pose.value, position=" ".join(position))

    def _hide(self) -> HideCommand:
        c_t = self._lexer.next()
        t = self._argument("缺少角色id")
        self.debug_builder.append_command(
            script_debug.Command(t.value, c_l=c_t.location, p_l=t.location)
        )
        return HideCommand(
            char=t.value
        )

    def _choice_line(self) -> Optional[Token | tuple[str, str, str, tuple[Location, Location, Location]]]:
        t = self._lexer.peek(None)
        if t is None or not self._is_literal(t):
            return None
        text_token = self._argument("缺少选项", dialogue=True)
        t = self._lexer.peek(None)
        if not t or t.type != TokenType.COLON:
            return text_token
        self._lexer.next()

        action = self._argument("缺少动作")

        label = self._argument("缺少动作参数")

        t = self._lexer.peek(None)
        if t and t.type == TokenType.NEWLINE:
            self._lexer.next()

        # 选项标题是普通文字，只有对白内的标记才产生动作。
        text = text_token.value
        for at, name in reversed(text_token.marks):
            text = text[:at] + "{{" + name + "}}" + text[at:]
        return text, action.value, label.value, (text_token.location, action.location, label.location)

    def _choice(self) -> tuple[ChoiceCommand | None, Token | None]:
        c_t = self._lexer.next()

        t = self._lexer.peek(None)
        choice_id = ""
        if t and t.type == TokenType.LITERAL:
            choice_id = self._lexer.next().value
            t = self._lexer.peek(None)
        if t and t.type == TokenType.NEWLINE:
            self._lexer.next()

        choices: list[tuple[str, str, str]] = []
        choice_locations: deque[tuple[Location, Location, Location]] = deque()
        t = None

        while True:
            c = self._choice_line()

            if isinstance(c, Token):
                t = c
                break
            elif isinstance(c, tuple):
                choices.append(c[:3])
                choice_locations.append(c[-1])
            elif c is None:
                break

        if not choices:
            logger.error("%s", self._error("选项块为空", c_t))
            return None, t
        self.debug_builder.append_command(
            script_debug.Choice(tuple(choices), c_l=c_t.location, p_ls=choice_locations)
        )

        return ChoiceCommand(choices=[*choices], choice_id=choice_id), t

    def _label(self) -> LabelCommand:
        c_t = self._lexer.next()
        t = self._argument("缺少标签")
        self.debug_builder.append_command(
            script_debug.Label(t.value, c_l=c_t.location, p_l=t.location)
        )
        return LabelCommand(
            label=t.value
        )
    
    def _jump(self) -> JumpCommand:
        c_t = self._lexer.next()
        t = self._argument("缺少标签")
        self.debug_builder.append_command(
            script_debug.Jump(t.value, c_l=c_t.location, p_l=t.location)
        )
        return JumpCommand(
            label=t.value
        )
    
    def _flag(self) -> FlagCommand:
        c_t = self._lexer.next()

        name_token = self._argument("缺少名称")
        value_token = self._argument("缺少值")
        name, n_l = name_token.value, name_token.location
        raw, v_l = value_token.value.lower(), value_token.location
        if raw not in ("true", "1", "yes", "false", "0", "no"):
            raise self._error("无法识别的值", value_token)
        value = raw in ("true", "1", "yes")

        self.debug_builder.append_command(
            script_debug.Command((name, value), c_l=c_t.location, p_l=(
                n_l.srow, 
                n_l.scol,
                v_l.erow,
                v_l.ecol
            ))
        )

        return FlagCommand(name=name, value=value)
    
    def _if(self) -> IfCommand:
        c_t = self._lexer.next()
        t = self._argument("缺少名称")
        self.debug_builder.append_command(
            script_debug.If(t.value, c_l=c_t.location, p_l=t.location)
        )
        return IfCommand(
            name=t.value
        )
    
    def _dialogue(self, token: Token) -> DialogueCommand:
        speaker = ""
        body = token
        if self._is_literal(self._lexer.peek(None)):
            if token.marks:
                raise self._error("说话人不能包含演出标记", token)
            speaker = token.value
            body = self._argument("缺少对白", dialogue=True)
        cue = ""
        voice = None
        pose = None
        # 差分附着在对白上，不增加命令序号，旁白也可指定画面中的角色。
        while (tag := self._lexer.peek(None)) and tag.type == TokenType.TAG:
            name, value = self._tag()
            if name == "voice":
                voice = value
            elif name == "cue":
                cue = value
            elif name == "pose":
                char, _, expression = value.partition("/")
                if not char or not expression or "/" in expression:
                    raise self._error("立绘标签应为 [pose:角色/表情]", tag)
                pose = (char, expression)
            else:
                raise self._error(f"未知对白标签 {name}", tag)
        self.debug_builder.append_command(
            script_debug.Command((speaker, body.value), c_l=token.location, p_l=body.location)
        )
        return DialogueCommand(speaker=speaker, text=body.value, voice=voice, pose=pose,
                               cue=cue, marks=body.marks)

    def parse(self) -> Generator[Command]:
        while (t := self._lexer.peek(None)) is not None:
            try:
                match t.type:
                    case TokenType.COMMAND:
                        match t.value:
                            case "scene":
                                yield self._scene()
                            case "se":
                                command = self._lexer.next()
                                clip = self._argument("缺少音效文件名")
                                self.debug_builder.append_command(
                                    script_debug.Command(clip.value, c_l=command.location, p_l=clip.location)
                                )
                                take = self._optional_tag("take") or ""
                                yield SoundCommand(clip.value, take)
                            case "bgm":
                                yield self._bgm()
                            case "show":
                                yield self._show()
                            case "hide":
                                yield self._hide()
                            case "choice":
                                c, t = self._choice()
                                if c is not None:
                                    yield c
                                if t:
                                    yield self._dialogue(t)
                            case "label":
                                yield self._label()
                            case "jump":
                                yield self._jump()
                            case "continue":
                                yield ContinueCommand(self._jump().label)
                            case "flag":
                                yield self._flag()
                            case "if":
                                yield self._if()
                            case "end":
                                self._lexer.next()
                                yield EndCommand()
                            case _:
                                logger.error("%s", self._error(f"未知指令 @{t.value}", t))
                                while (bad := self._lexer.peek(None)) is not None:
                                    self._lexer.next()
                                    if bad.type == TokenType.NEWLINE:
                                        break
                    case TokenType.LITERAL | TokenType.STR:
                        yield self._dialogue(self._argument("缺少正文", dialogue=True))
                    case TokenType.NEWLINE:
                        self._lexer.next()
                    case _:
                        raise self._error(f"意外 Token {t.type.name}")
            except ScriptSyntaxError as e:
                logger.error("%s", e)
                while (bad := self._lexer.peek(None)) is not None:
                    self._lexer.next()
                    if bad.type == TokenType.NEWLINE:
                        break
