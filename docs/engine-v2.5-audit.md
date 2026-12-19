# 视觉小说引擎 V2.5 架构与问题初查

基线为 `engine-v2.5` 的 `75cd322`。本次检查覆盖源码、仓库资源和单元测试。下文的交互表现根据代码推断，尚未启动图形窗口或试听音频。

## 从启动到播放

1. `run.py` 将 `./src/` 加入模块搜索路径，调用 `src.main.main()`。资源路径也相对工作目录解析，启动时应位于仓库根目录。
2. `src/main.py` 的 `GameWindow` 创建 pyglet 窗口，按每秒 60 次调度 `Game.update`。绘制由窗口的 `on_draw` 触发。
3. `src/core/game.py` 的 `Game.init_subsystems` 组装资源、音频、存档、脚本、图层和界面。标题、剧情、CG、音乐室和角色鉴赏各有更新与输入分支。设置作为 UI 面板叠加在当前状态上。
4. `src/script/parser.py` 将脚本解析为命令列表和调试器。执行器逐条执行命令，命令通过事件总线通知游戏。例如 `BGMCommand → audio:bgm → Game._on_bgm → ResourceManager.get_audio → AudioManager.play_bgm`。音乐室另有直接调用播放接口的路径。
5. `src/graphics/layer.py` 管理共享的 Batch 和绘制分组。`main_menu.py`、`ui.py` 和 `gallery.py` 各自管理控件。点击有时直接交给菜单，有时通过事件总线交给 UI，拖动和松开则由游戏直接转发。

## 优先排查的问题

| 现象 | 代码依据 | 建议验证方式 |
| --- | --- | --- |
| 曲目可能无声 | `resources/data/music.json` 引用了 `bgm/bgm01.ogg` 等文件。当前 resources 下未找到 OGG、MP3、WAV 或 FLAC 文件 | 先用已知可播放的短音频分别测试剧情和音乐室，区分文件缺失、解码失败和播放器故障 |
| 调低音量后切歌又变响 | `SettingsPanel` 调用 `set_volume`，但 `play_bgm` 会重写同一份 `_volumes`。剧情传入 0.7，音乐室传入 0.6 | 将 BGM 静音，再切歌、进入音乐室并返回，确认静音保持。独立保存通道音量和曲目增益 |
| 新 BGM 可能排在旧曲后面 | `src/audio/audio_manager.py` 的 `play_bgm` 取消淡出后直接调用 `queue` 和 `play`，没有先切走当前源 | 用两段易区分的音频测试循环中换歌、淡出中换歌、同曲重播，核对实际播放源与开始事件 |
| 语音和音效滑块难以验证 | `DialogBox.show_text` 保留 voice 参数但未播放。src 中未找到接入 `play_voice` 和 `play_se` 的业务调用 | 补齐对白语音和按钮音效触发点，逐通道调音并检查互不影响 |
| 设置中按 Esc 会退出窗口 | `GameWindow.on_key_press` 提前拦截 Esc，`Game.handle_escape` 只处理鉴赏模式，UI 内的关闭面板逻辑收不到该按键 | 从标题打开设置，按 Esc 应只关闭设置。剧情回看也应优先关闭最上层面板 |
| 重开设置后显示值回到默认 | `SettingsPanel.hide` 销毁控件，重建时音量读私有字段，文本速度和菜单遮罩按默认值 60 和 0.55 显示。现有回调可能仍在生效 | 分别检查重开面板后的显示值、实际效果和重启后的值。将偏好与剧情存档分开保存 |
| 缩放或全屏后布局有错位风险 | 窗口发出 `Event.RESIZE`，src 中未找到订阅者。UI 初始化时使用配置宽高，默认 1280 × 720 | 用 640 × 360、默认尺寸和全屏检查文字边界、滑块命中和菜单点击，并核对 F11 与全屏按钮状态 |

## 测试基线与改动顺序

Windows、Python 3.13.11 下运行 pytest，临时目录置于可写的工作区内，119 项通过、9 项失败、1 项跳过。默认沙箱临时目录曾引起 13 项存档测试权限错误，换目录后这些测试通过。

1. 先更新 `tests/test_script.py` 的 `TestParser`。九项失败都沿用旧接口，把 `parse()` 的二元组当作命令列表。可参照 `ScriptExecutor` 解包，并单独验证调试信息。再补充设置和换歌的回归测试。
2. 修复 Esc 路由和音频切换，统一偏好读取、应用和保存。旧分支 `audio-system-overhaul` 修改的是 `gal_lib/`，可参考其测试场景，当前实现位于 `src/`。
3. 统一布局尺寸与输入坐标，再调整视觉风格。先用标题和设置页确定字号层级、间距、悬停与选中状态、滑块数值反馈，再应用到对话框和鉴赏页。
