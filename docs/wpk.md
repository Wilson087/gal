# WPK 打包器

工具位于 `tools/packer.py`，只依赖 Python 3.13 标准库。构建工具独立于游戏进程，玩家侧启动不会触发打包。当前游戏继续从普通目录加载资源。

## 配置项目

`game.toml` 的父目录就是项目根目录，可与引擎放在不同位置。一个独立项目的最小示例如下。

```toml
[game]
title = "海边的约定"
entry = "intro.ws"

[packages]
story = ["scripts/intro.ws", "data"]
art = ["images"]
```

- 入口相对 `resources/scripts/`。标题背景按 `game.backgrounds` 列出的顺序尝试，路径相对 `resources/`。菜单音效 `game.menu_sound` 相对 `resources/se/`。
- `[packages]` 左侧填写包名，不带后缀。右侧逐项指定 `resources/` 内的文件或目录。目录递归收集普通文件，空目录不打包。路径直接写入 ZIP，例如 `images/海边.png`，没有额外的 `resources/` 前缀。
- 当前项目将 `resources/ui/` 的布局和样式放入 game 包，`components/spring.py` 作为项目代码保留在包外。
- 当前项目仅收录共通线剧本，原型脚本 `title.ws`、`prologue.ws` 不在计划内。角色和 CG 素材按图片目录收录。添加个人线时可单独增加 `route_sora = ["scripts/routes/sora.ws", "extras/sora"]`，并将与其他包重叠的目录改为更具体的范围。
- 一次构建的不同包不允许重复收录同一路径。要生成更新包，可另建项目目录，按基础包中的相对路径放置要替换的文件。运行时加载顺序、覆盖和版本兼容尚未实现。

## 使用

无参数等于 `plan`。下列命令只查看计划，适合先检查是否误选了源文件、未发布剧情或多余素材。

```powershell
python tools/packer.py
python tools/packer.py plan --only game -v
python tools/packer.py plan --project "D:/Games/另一款游戏" -v
```

只有 `build` 会生成资源包。默认输出到项目下的 `build/data/`，用 `--output` 可指定其他目录。输出不能位于资源目录内。已有同名文件默认不覆盖，确认需要替换后可显式使用 `--replace`。

```powershell
python tools/packer.py build --project "D:/Games/另一款游戏" --only story
python tools/packer.py list "D:/Games/另一款游戏/build/data/story.wpk"
python tools/packer.py verify "D:/Games/另一款游戏/build/data/story.wpk"
```

构建按文件写入临时包，支持 ZIP64。全部临时包完成格式、文件名、字节数和 CRC 检查后，才逐包发布。多包发布不提供整批事务回滚。`list` 只读取清单，`verify` 还会读取条目数据核对 CRC，不向磁盘解包。

## 格式与边界

WPK 是标准 ZIP 容器，条目压缩方法为 0（仅存储）。通用 ZIP 工具能浏览和提取素材。CRC 用于检查数据损坏，不能证明发布者身份。若将来需要限制素材访问或验证补丁来源，应另行设计，不要依赖扩展名。
