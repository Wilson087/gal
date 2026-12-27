"""旧版 .ws 分层、源码位置和错误恢复。"""
from io import StringIO

import pytest
import tests._mocks

from src.script.parser import Lexer, Location, Parser, PrimaryLexer, PrimaryTokenType as P, TokenType as T


def commands(source):
    return list(Parser(StringIO(source)).parse())


def test_boundaries_and_context():
    assert [t.type for t in PrimaryLexer(StringIO("[]"))] == [P.LBRACKET, P.RBRACKET]
    src = '"澪" "打开[声音] # @x: {{mio-lean}}好"[pose:澪/海风][cue:abc]'
    tokens = list(Lexer(StringIO(src)))
    assert [t.type for t in tokens] == [
        T.STR, T.LITERAL, T.STR_END, T.STR, T.LITERAL, T.MARK, T.LITERAL, T.MARK_END,
        T.LITERAL, T.STR_END, *([T.TAG, T.LITERAL, T.COLON, T.LITERAL, T.TAG_END]*2)]
    assert tokens[4].value == "打开[声音] # @x: "
    for token in tokens:
        start = token.location.scol
        assert src[start:token.location.ecol] == token.value
    line, = commands(src)
    assert line.text == tokens[4].value+"好"
    assert line.marks == ((len(tokens[4].value), "mio-lean"),)
    assert line.pose == ("澪", "海风") and line.cue == "abc"


def test_escapes_preserve_following_characters_and_marker_positions():
    line, = commands(r'"A\nHello\101\x42\u7a79\U0001F600\N{SPACE}\qword\{{literal\}}{{a}}{{b}}!"')
    prefix = "A\nHelloAB穹😀 \\qword{{literal}}"
    assert line.text == prefix+"!"
    assert line.marks == ((len(prefix), "a"), (len(prefix), "b"))
    assert commands(r'"\"\\\[\]"')[0].text == '"\\[]'
    assert commands('"一\\\n二"')[0].text == "一二"


def test_long_line_multiline_and_comment():
    raw = '"'+('长'*2047)+'{{a}}\n乙" # one two @end\n# ignored words\n"ok"'
    tokens = list(Lexer(StringIO(raw)))
    assert tokens[2].location == Location(1,2048,1,2050)
    assert tokens[5].location == Location(1,2053,2,1)
    assert tokens[-1].location == Location(4,3,4,4)
    first, second = commands(raw)
    assert first.text.endswith("\n乙") and second.text == "ok"


def test_quoted_arguments_choices_and_eof():
    src = """@scene '新港 渡轮' [fade:0.65]
@se knock[take:door_out]
@choice friday
"听{{原声}}": jump radio
"甲{{a}}乙" [voice:"a b"]
@show 澪 海风 at right"""
    scene, sound, choice, line, show = commands(src)
    assert scene.scene_id == "新港 渡轮" and scene.fade == .65
    assert sound.take == "door_out"
    assert choice.choices == [("听{{原声}}", "jump", "radio")]
    assert line.voice == "a b" and line.marks == ((1, "a"),)
    assert show.position == "right"


@pytest.mark.parametrize("bad", ['"错"[pose:穹/开心', '"甲{{bad}"', '"坏"[bad:x]', r'"错\xGH"', '"{{}}"'])
def test_invalid_line_does_not_consume_next_line(bad, caplog):
    result = commands(bad+'\n"下一句"')
    assert len(result) == 1 and result[0].text == "下一句"
    assert "<memory>:1:" in caplog.text


def test_unterminated_string_reports_opening(caplog):
    assert not commands('  "未闭合')
    assert "<memory>:1:3" in caplog.text


def test_empty_choice_keeps_following_command(caplog):
    end, = commands("@choice\n@end")
    assert type(end).__name__ == "EndCommand"
    assert "选项块为空" in caplog.text


def test_unknown_escape_keeps_source_and_warns_once(caplog):
    src = StringIO('# ignored \\z\n"澪\\q后续\\n文字"')
    src.name = "场景.ws"
    line, = Parser(src).parse()
    assert line.text == "澪\\q后续\n文字"
    assert len(caplog.records) == 1
    assert "场景.ws:2:3: 未知转义 \\q" in caplog.text
    assert caplog.records[0].levelname == "WARNING"
