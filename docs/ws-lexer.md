# 旧版 .ws 的引号、标签和演出标记

适用于现有的 [解析器](../src/script/parser.py)。新解释器的语言设计独立进行。

- PrimaryLexer 按物理行扫描，区分左右方括号、花括号、引号和转义。Token 的行号从 1 开始，列号从 0 开始，结束列不包含在内。日志为便于查找将列号显示为从 1 开始。
- Lexer 输出成对的 STR / STR_END、TAG / TAG_END、MARK / MARK_END。引号中的普通内容复用 LITERAL，保留空白、冒号、方括号、# 和 @。引号外的 # 忽略至行尾。
- Parser 读取成对边界，校验标签名与参数，把句中动作记录为解码后正文的字符偏移。相邻动作按源码顺序执行，不增加命令序号。

~~~text
"澪" "请打开[声音]页面。{{mio_lean}}听到了吗？"[voice:sample][pose:澪/海风]
"要显示标记本身，就写 \{{mio_lean\}}。"
@scene "新港渡轮" [fade:0.65]
@se knock [take:door_out]
~~~

字符串可用单引号或双引号。支持反斜杠续行、常见控制字符、引号、反斜杠、方括号、花括号、最多三位八进制，以及 \xHH、\uHHHH、\UHHHHHHHH、\N{名称}。未知转义如 \q 按原样显示并记录警告。格式错误的已知编码、未闭合的标记或标签仍按语法错误处理。换行可出现在引号内，因此缺失结束引号可能影响后续行。

在仓库根目录运行 python -m pytest -q tests/test_lexer.py tests/test_script.py 进行专项验证。
