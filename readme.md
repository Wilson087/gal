# Visual Novel Engine V2.5

基于 **pyglet 2.1+** 的现代视觉小说引擎，从零重写。
事件驱动架构，弱引用事件总线，状态机分发，惰性加载 + LRU 缓存资源管理。

## 《春日来信》共通线 · 给学海鸥的人

四月，临海学校的旧放送室即将交还钥匙。春日野穹送来最后一封来信，想借走七分钟的播出时间。你和录音搭档朝仓澪得在开放日前找出一种能把沉默播出去的办法。

在仓库根目录运行 `python run.py`，选择「开始游戏」。五次二选一会改变对话、一起度过的时光和最后一次广播。共通线约 25–35 分钟。结尾第六次选择拆信，分别进入穹篇《续借一次》和澪篇《空白的那一轨》，两条路线均可继续到第二封。穹篇《柠檬的余数》和澪篇《一人一边》各有一次专属选择，影响约会和回信内容。无角色配音，包含四首器乐曲和短音效。

- 默认入口在 `resources/scripts/common.ws`。旧示例保留在 `prologue.ws`，可以通过 `game.toml` 的 `game.entry` 切换。
- 对话框左侧提供存档和读档。共 100 个手动存档位，切换分支前可以在选择画面保存。游戏不会自动保存阅读进度。返回标题请打开剧情中的「设置」，点击「返回标题」并确认。
- 存档在 `saves/` 下，`preferences.json` 保存设置，`unlocks.json` 保存跨周目的画廊和音乐解锁。脚本改动可能使旧进度位置失效。
- 设置 → 程序 → 仅跳已读可切换 F7 与 Ctrl 的快进范围。默认快进全部对白，遇选项停下。回看标出本周目已选文字，已读记录独立保存在玩家目录 read.json。
- 剧本支持句中动作，例如 `"再不进来，{{handle}}我就要去开门了。"`，以及 `@scene 放送室 [fade:0]` 直切。详见 [句中演出](docs/ui.md)。
- F5 打开回看，用「上一处选择」「下一处选择」或左右键定位。点击「回到选择」并确认可重选，原选择后的本周目进度会被舍弃。重选快照只在内存中保留，重新开始、返标题或成功读档后清空。手动档、快速档、鉴赏解锁和已读记录不受影响。
- 选择时显示「等待选择」，自动模式暂时挂起。存档卡显示场景与选择短名。读档时恢复角色动作与姿态，旧档仍可使用原站位。
- 澪篇第一封的门内外样段建议用耳机体验。门外偏右、门内偏左，对话框标出声道。拟音使用已有敲门素材与新制的把手、脚步音，台词仍以文字呈现。配置见 [演出提示](resources/data/cues.json) 和 [UI 文档](docs/ui.md)。
- F11 使用显示器的桌面分辨率。文字按帧缓冲缩放重新生成字形，场景按 16∶9 等比显示，其他宽高比会留边。
- 旧字节码调试器已由维护者停用。当前解析器统一返回 `DummyDebugger`，`AppConfig.debug` 不会启用字节码跟踪。
- 第二封新增冰淇淋店和渡轮甲板两处场景、四张便服立绘、两张专属 CG。画廊随剧情解锁。完成第一封后继续阅读即可进入第二封。

### 剧情立绘切换

新差分使用 `角色全名-服装-S-表情或动作.png` 命名。S 沿用素材库的远景构图档位，人物画到大腿附近，和 PNG 文件的像素尺寸无关。共通线新图均为 1024 × 1536 透明 PNG。原来的 `穹-春信.png` 和 `澪-录音.png` 保留原名。

在 `resources/data/characters.json` 中，`script_name` 是剧本角色名，`portraits` 将表情名映射到资源相对路径。剧情和立绘鉴赏共用这份清单。未配置映射的旧立绘仍按 `images/角色-姿态.png` 加载。

```text
@show 穹 春信 at left
@show 澪 录音 at right
"穹" "那就让他插一下。" [pose:穹/认真]
"澪低下头，放下了手里的录音机。" [pose:澪/落寞]
```

`@show` 用于出场和安排站位。对白或旁白末尾的 `[pose:角色/表情]` 只改变在场角色的立绘，保持原站位，直到下一次换图、离场或切换场景。每句可标一个角色，可以和 `[voice:文件名]` 同时使用。标签不额外占用剧本指令编号。

## 游戏项目与 WPK 工具

本仓库根目录是《春日来信》的项目目录。启动器和打包器共用 [game.toml](game.toml)。运行 `python run.py` 加载默认项目，`python run.py --project "D:/Games/另一款游戏"` 加载指定目录的游戏。也可直接指定配置文件。资源与存档分别位于配置文件旁的 `resources/` 和 `saves/`，不随终端的工作目录改变。

打包器仅使用 Python 3.13 标准库。运行 `python tools/packer.py` 或 `python tools/packer.py plan -v` 只预览，不会创建输出目录。WPK 内部为 ZIP，所有条目使用 `ZIP_STORED`，保留目录和文件名，不压缩、不加密。**当前引擎只读取散装目录**，请保留原始资源。详见 [打包器使用说明](docs/wpk.md)。

## 项目结构

```
├── src/                       # 源代码目录
│   ├── main.py                # GameWindow 入口（vsync / 60fps / 焦点暂停）
│   ├── config.py              # 全局常量 + AppConfig dataclass
│   ├── audio/
│   │   └── audio_manager.py   # AudioManager — 3 通道音频（BGM/Voice/SE）
│   ├── core/
│   │   ├── events.py          # Event 枚举 + GameState 枚举 + EventBus（弱引用）
│   │   ├── game.py            # Game 中枢 — 12 子系统 + 状态机分发
│   │   └── state.py           # SaveData / CharEntry 存档数据容器
│   ├── graphics/
│   │   ├── sprite_actor.py    # SpriteActor — 精灵封装 + 4 种补间动画
│   │   ├── layer.py           # LayerManager — 6 层渲染 + 淡入淡出
│   │   ├── ui.py              # UIManager — 对话框 / 选项 / 回看 / 设置路由
│   │   ├── backlog.py         # 历史回看与滚动列表适配
│   │   ├── dialogue.py        # 剧情对白、打字进度、选项与工具栏绑定
│   │   ├── settings.py        # 设置分页与偏好绑定
│   │   ├── slots.py           # 存读档分页、删除与确认框
│   │   ├── gallery.py         # CG 画廊 / 立绘鉴赏
│   │   ├── music.py           # 音乐鉴赏、试听和播放控制
│   │   └── main_menu.py       # 主菜单 — 图形化按钮 + 键盘/鼠标交互
│   ├── script/
│   │   ├── commands.py        # Command ABC + 11 具体指令
│   │   ├── parser.py          # .ws 脚本解析器（PrimaryLexer → Lexer → Parser）
│   │   ├── executor.py        # ScriptExecutor — 生成器驱动脚本执行
│   │   ├── script_debug.py    # 脚本调试 — 编译 .ws 为 CPython 字节码
│   │   └── magic_tool.py      # CPython 3.13 行表/异常表编码工具
│   └── systems/
│       ├── resource.py        # ResourceManager — LRU 缓存 + 线程后台预加载
│       └── save_system.py     # SaveSystem — JSON + MD5 + 原子写入
├── resources/
│   ├── data/                  # JSON 配置（gallery.json / music.json / characters.json）
│   ├── images/                # 背景（校门/教室/客厅/商场/家门口）+ 春日野穹立绘差分
│   └── scripts/               # 剧本文件（common.ws / title.ws / prologue.ws）
└── tests/
    ├── _mocks.py              # 统一 mock 环境（pyglet / PIL）
    ├── test_event_bus.py      # 7 个
    ├── test_resource.py       # 13 个
    ├── test_sprite_actor.py   # 17 个
    ├── test_layer.py          # 13 个
    ├── test_audio.py          # 14 个
    ├── test_script.py         # 19 个
    ├── test_save.py           # 13 个
    ├── test_ui.py             # 27 个
    └── test_main_menu.py      # 6 个
```

## 快速开始

```bash
# 安装依赖
python -m pip install pyglet==2.1.14 Pillow

# 启动引擎
python run.py
```

### 窗口操作

| 按键 | 功能 |
|------|------|
| `F11` / `Alt + Enter` | 全屏切换 |
| `F1` | 关于游戏与引擎版本 |
| `F2` / `F3` | 打开存档 / 读档面板 |
| `Shift + F2` / `Shift + F3` | 快速保存 / 快速读取，独立进度位于 `saves/quick/` |
| `F4` | 返回标题，默认先确认 |
| `F5` / `Page Up` | 打开回看，F5 可再次关闭 |
| `Home` / `End` | 回看中定位最早 / 最新记录 |
| `Page Up` / `Page Down` | 回看中翻页，到最新记录后再向下翻页返回剧情 |
| `F6` / `F7` | 开关自动播放 / 持续快进 |
| `F8` | 打开或关闭设置 |
| `F9` | 重播本句语音。无配音时显示提示 |
| `Page Down` | 推进对白或向后翻阅历史记录 |
| `Tab` / `Shift + Tab` | 菜单、分支、设置分页的下一项 / 上一项 |
| `←` / `→` | 前移 / 后移焦点，切换设置分页 |
| 按住 `Ctrl` | 快进对白，遇到选项停止 |
| `Esc` / 鼠标右键 | 剧情中打开设置 / 关闭面板 / 标题界面确认退出 |
| 右上角返回按钮 | 仅在面板和鉴赏页显示，返回上一层 |
| `↑` | 打开对话回看 / 选项菜单上移 |
| `↓` | 选项菜单下移 |
| `Enter` / `Space` | 推进对白 / 选项确认 |
| 鼠标左键 | 推进对话 / 点击交互 |
| 鼠标滚轮 | 回看滚动 / 画廊滚动 / 音乐列表滚动 |

存档和读档页的已占用卡片右上方有「删除」。核对槽位、时间和摘要后，点击「确认删除」将永久移除该进度及对应缩略图，不会重置设置或鉴赏解锁。空槽不显示删除按钮。

返回操作一次只退一层。确认框取消后保留原页码，CG 大图先退回网格。标题页按 Esc、右键或点「退出游戏」默认需确认。系统设置分为显示、程序、文本、声音、确认、快捷键六页。确认页可以单独开关提示，永久删除存档始终需要确认。快速保存默认直接覆盖快速存档，不影响手动存档。

## 核心设计

### GameState 状态机

引擎按 `GameState` 枚举分发 update / draw / 输入：

```
TITLE → NOVEL → CG_GALLERY / MUSIC_ROOM / CHARACTER_VIEWER / SETTINGS
  ↑        ↓
  └────────┘ (scene_end / ESC)
```

- **TITLE**: 标题画面（主菜单图形按钮 + 背景遮罩）
- **NOVEL**: 视觉小说模式（脚本执行 + 图层渲染 + UI）
- **CG_GALLERY**: CG 画廊（虚拟缩略图网格 → 全屏翻页，仅已解锁）
- **MUSIC_ROOM**: 音乐鉴赏（曲目解锁、暂停续播、定位、循环、切歌和音量控制）
- **CHARACTER_VIEWER**: 立绘鉴赏（部件切换变体 + 截图保存 PNG）
- **SETTINGS**: 设置面板（音量和文本速度滑块 + 全屏切换）

### EventBus — 弱引用事件总线

```python
from core.events import EventBus, Event

bus = EventBus()
bus.on(Event.CLICK, my_handler)          # 订阅（自动弱引用包装）
bus.emit(Event.CLICK, x=100, y=200)      # 触发
bus.off(Event.CLICK, my_handler)         # 退订（按 __func__ + __self__ 身份比对）
```

- **弱引用**：监听对象被删除后回调自动失效，不阻止 GC。
- **惰性清理**：`emit()` 时自动回收死引用，无后台线程。
- **错误隔离**：单个回调异常不影响其他监听器。
- **15 个预定义事件** + 任意裸字符串事件。

### Game — 引擎中枢

`Game` 类持有 12 个子系统槽位。`init_subsystems(window)` 按 Layer 0→10 构造并注册全部子系统：

```
Layer  0: flags / variable_bank      — 独立 dict（非共享引用）
Layer  1: resource_manager           — 资源加载 / LRU 缓存
Layer  2: audio                      — 3 通道音频 (BGM/Voice/SE)
Layer  3: save_system                — JSON+MD5 原子存档
Layer  4: script_executor            — .ws 剧本执行
Layer 10: layers / ui_manager        — 6 层渲染 + 对话框/选项/回看/设置
附加:     cg_gallery / music_room / character_viewer / main_menu
```

`update(dt)` / `draw()` / `on_click()` / `handle_mouse_*` 全部按 `GameState` 分发。

### .ws 剧本系统

```
@scene classroom           # 场景切换（自动匹配 images/classroom.png）
@bgm bgm01                 # BGM 切换
@show rei smile at center  # 显示立绘（支持多词位置如 "far left"）
@hide rei                  # 隐藏立绘
@flag met_rei true         # 设置旗标
@flag cg001_seen true      # CG 解锁旗标
@if met_rei                # 条件分支（假则跳过下一条指令）
@jump target               # 无条件跳转
@label target              # 跳转标签
@choice                    # 选项菜单
"一起吃饭": jump lunch
"拒绝": jump decline
"玲" "早上好～"             # 对话
"今天天气晴朗"              # 对话（旁白）
@end                       # 场景结束

# 这是注释（井号开头）
```

- **三层解析器**：PrimaryLexer（正则词法）→ Lexer（转义/字符串/注释）→ Parser（指令识别）
- **生成器驱动**：阻塞命令（对话/选项）yield 等待下一帧，非阻塞命令自动推进。
- **无限循环保护**：连续执行超过 `MAX_SCRIPT_ADVANCE=1000` 条强制停止。
- **选项处理**：选项菜单通过 `"choice"` / `"choice_selected"` 事件与 UI 联动。
- **条件分支**：`@if` 检查旗标，真则继续，假则跳过下一条指令。
- **注释支持**：`#` 开头到行尾，自动跳过。

### 脚本调试器 — CPython 字节码编译

可将 .ws 脚本编译为 CPython 3.13 字节码，生成的可执行代码对象可直接调用，用于调试跟踪。

```
@jump l         → LOAD_CONST l → YIELD_VALUE → ... → JUMP_FORWARD/BACKWARD
@if f           → LOAD_CONST f → YIELD_VALUE → ... → TO_BOOL → POP_JUMP_IF_FALSE
@choice          → LOAD_CONST ((x, act, lbl), ...) → YIELD_VALUE → COPY → COMPARE_OP → ...
```

依赖 CPython 3.13+ 内部机制（行表 / 异常表编码）。

### ResourceManager — 游戏资源统一入口

游戏启动、新游戏、读档和鉴赏使用同一个资源根目录。替换整套散装素材时只需设置 `AppConfig(resource_root="D:/Games/Spring/resources")`。默认目录下包含 `images/`、`bgm/`、`se/`、`scripts/` 和 `data/` 等。继续兼容配置中的旧式 `resources/data/...`、`resources/scripts` 写法。

- 三份 JSON 清单通过 `read_json()` 读取。剧本通过 `open_text()` 逐段读取，同时保留文件名供调试定位。
- `script_root` 默认是 `scripts`，`opening_script` 和存档里的剧本名相对该目录，例如 `routes/sora.ws`。独立调用 `parse(filepath)` 仍可传入本地文件路径。
- 存档、偏好、解锁记录和日志仍写在各自的可写目录。字体仍按系统字体名称加载。当前版本只支持普通资源目录。

```python
from systems.resource import ResourceManager

rm = ResourceManager(data_root="resources", max_images=32, max_audio=16)
img = rm.get_image("images/放送室.png")
bgm = rm.open_music("bgm/潮汐表.mp3")
config = rm.read_json("data/characters.json")
script = rm.read_text("scripts/common.ws")
rm.preload_image("images/穹-春信.png")  # 后台预加载
rm.clear_scene(keep_audio=True)             # 场景切换
rm.shutdown()
```

- **LRU 缓存**：图像 / 音频独立 `OrderedDict`，容量可配。
- **后台预加载**：daemon 线程 + `queue.Queue`，PIL 解码在后台（不碰 OpenGL）。
- **路径安全**：`..` 穿越检测，解析后校验实际目标位于资源目录内。
- **场景版本号**：`clear_scene` 自动丢弃旧场景预加载任务。
- **PIL 可选**：未安装时跳过预加载，降级为同步 `pyglet.image.load()`。

### SpriteActor — 精灵 + 补间动画

```python
actor = SpriteActor(image, x=640, y=360, batch=batch, group=group)
actor.move_to(800, 400, 1.0, easing=ease_in_out_quad).fade_to(128, 0.5)
actor.update(dt)
actor.delete()
```

- **4 种补间**：`move_to` / `fade_to` / `scale_to` / `rotate_to`，链式调用。
- **覆盖规则**：同名属性互相覆盖，不同属性并行运行。
- **NaN 防护**：`duration` 必须为有限非负值。
- **生命周期**：自维护 `_deleted` 标志，不依赖 pyglet 私有 API。

### LayerManager — 6 层渲染

```python
lm = LayerManager(width=1280, height=720)
lm.set_background(bg_image)
actor = lm.show_sprite(Layer.MID, chara_img, (640, 200))
lm.fade_out(1.0, color=(0, 0, 0))
lm.fade_in(0.5)
lm.update(dt)
lm.draw()
```

- **6 层**：`BG → BEHIND → MID → FRONT → EFFECTS → UI`，`Group(order=N)` + 共享 `Batch`。
- **层管理器开放 API**：`batch` 属性 + `get_group(layer)` 供 UI 和鉴赏模式使用。
- **淡入淡出**：可配置覆盖颜色（黑/白/红），自动释放旧 overlay。
- **死精灵清理**：即使 `dt=0` 也清理已删除 actor。

### AudioManager — 3 通道音频

```python
audio = AudioManager(event_bus=events)
audio.play_bgm(source, volume=0.8, loop=True)
audio.play_voice(source, volume=1.0)
audio.play_se(source, volume=0.6)
audio.stop_bgm(fade_out=2.0)
audio.set_volume("bgm", 0.5)
audio.pause_all()
audio.resume_all()
```

- **BGM**：淡出完成后自动 `unschedule`，无定时器泄漏。
- **Voice**：新语音自动中断上一句。
- **SE**：8 播放器池，round-robin 分配。
- **音乐鉴赏**使用独立的试听播放器，随主音量和 BGM 音量变化。成功开始试听后暂停原配乐和交叉淡化，退出时恢复先前正在播放的流。单曲播放结束默认停止，可手动开启单曲循环。
- **set_volume** 会按当前混音进度重新计算各通道实际音量。
- **设备检测**：构造时自动探测音频设备，不可用时所有方法静默跳过。

### UI 模块

[主菜单](resources/ui/title.json)、[设置分页](resources/ui/settings.json)、[存读档列表](resources/ui/slots.json)、[确认弹窗](resources/ui/confirm.json)、[剧情对话框](resources/ui/dialogue.json)、[分支选项](resources/ui/choices.json)、[历史回看](resources/ui/backlog.json)、[音乐鉴赏](resources/ui/music.json)、[CG 画廊](resources/ui/cg.json)和[立绘鉴赏](resources/ui/characters.json)均使用 [UI 运行时](src/ui/)。项目资源管理器读取布局，[项目组件](components/spring.py) 提供双语按钮、花瓣、Logo 和渐变装饰等。各布局可分别省略，缺省时使用引擎内置字典。详见 [扩展接口与布局示例](docs/ui.md)。

**请只运行可信项目**。配置了 `[ui].module` 的项目启动时会运行指定的 Python 模块。普通 JSON 布局只使用已注册的名字。


| 组件 | 功能 |
|------|------|
| `DialogBox` | 打字机效果 + 长句分页 + 说话人 + 闪烁提示 + 工具栏 + 历史记录 |
| `ChoiceMenu` | Repeater 选项模板 + 键盘导航 + 鼠标悬停 + 选中事件 |
| `MusicRoom` | 虚拟曲目列表、播放控制、进度定位与音量同步 |
| `BacklogViewer` | 虚拟列表 + 变高对白行 + 滚轮、滚动条和键盘翻页 |
| `SettingsPanel` | BGM/Voice/SE 音量滑块 + 文本速度滑块 + 菜单遮罩滑块 + 全屏切换 |
| `StoryMenu` | 存读档、删除、关于和操作确认 |
| `UIManager` | 事件路由（settings > backlog > choice > dialog） |

- 百分比定位，分辨率无关。
- 依赖注入（Batch / Group / EventBus / AudioManager）。
- 交互逻辑与绘制分离，可纯状态测试。
- **↑ 键快捷打开对话回看**（DialogBox 可见时）。

### SaveSystem — 存档管理

```python
ss = SaveSystem(save_root="saves")
ss.save(slot=1, data=save_data)       # 原子写入（.tmp → os.replace）
loaded = ss.load(slot=1)              # MD5 校验 + 版本迁移
ss.list_slots()
ss.delete(slot=1)
ss.save_thumbnail(slot=1, png_bytes)
```

- **JSON + MD5**：checksum 防篡改。
- **原子写入**：先写 `.tmp`，`os.replace` 替换，中途崩溃不损坏旧存档。
- v3 检查点将展示摘要与节点身份分开。同一版本核对位置与身份，跨版本仅在流程指纹一致且选择编号唯一时重定位选择。对白档不跨剧本修订恢复。v1 在内存补齐 v2 字段，v2 仍按旧规则读取并提示验证局限，未来版本拒读。
- `@choice friday_letter` 可给选择点指定剧本内唯一编号。原有独占一行的 `@choice` 仍可用，未编号的选择不跨版本重定位。当前选项以目标标签为标识，校验有序目标与动作。文件中间的 `@end` 也会结束本次执行。
- **缩略图**：独立 PNG 文件，不嵌入 JSON。
- **槽位边界**：所有方法校验 `[0, MAX_SAVE_SLOTS)`。

### 鉴赏模式

| 模式 | 说明 |
|------|------|
| `CGGallery` | 虚拟缩略图网格，左右键切换已解锁大图，滚轮缩放，拖动平移，Home 复位。 |
| `MusicRoom` | 垂直曲目列表 + 播放/暂停 + 进度条。按旗标解锁。滚动列表。 |
| `CharacterViewer` | 左侧面板角色选择 → 部件切换变体（表情/服装/姿态）→ 截图保存 PNG。 |

JSON 配置文件路径从 `AppConfig` 读取。

### 主菜单

图形化标题画面，提供 7 个按钮：

```
开始游戏 → 继续游戏 → CG 画廊 → 音乐鉴赏 → 立绘鉴赏 → 设置 → 退出游戏
```

- 背景遮罩让文字更清晰，透明度可通过设置面板调节。
- 键盘 `↑↓` 导航 + `Enter/Space` 确认。
- 鼠标悬停高亮 + 左侧高亮条。
- 选中通过 event_bus 发出 `"menu_select"` 事件，由 Game 层按 tag 分发。

## 配置

```python
from config import AppConfig
import logging

config = AppConfig(
    width=1280, height=720,
    debug=True,
    log_level=logging.DEBUG,
    log_file="logs/engine.log",
    gallery_data="data/gallery.json",
    character_data="data/characters.json",
)
```

全部常量收敛到 `config.py`，`AppConfig` 所有字段有默认值。

## 开发

```bash
# 类型检查（pyright）
pyright

# 运行测试（全 mock，零 GPU 依赖）
pytest tests/ -v
```

- **CPython 3.13（已验证 3.13.11）**（解析器使用 3.12 泛型语法；`script_debug.py` 需要 CPython 3.13+）
- **129 个单元测试**：event_bus(7) + resource(13) + sprite_actor(17) + layer(13) + audio(14) + script(19) + save(13) + ui(27) + main_menu(6)
- 全部测试 mock 掉 pyglet / PIL，CI 可跑

### 测试文件

所有测试使用 `tests/_mocks.py` 注入统一 mock 环境：

```python
# 在测试文件头部
import tests._mocks  # 自动 mock pyglet + PIL
```

## 更新历史

- **refactor: 将 modes 包合并到 graphics** — `modes/` 删除，gallery/main_menu 移到 `graphics/`
- **UP 键快捷打开对话回看** — DialogBox 可见时按 ↑ 打开 BacklogViewer
- **脚本解析器重构** — 新增三层解析架构（PrimaryLexer/Lexer/Parser），支持转义序列、字符串字面量、注释
- **新增脚本调试工具** — 将 .ws 脚本编译为 CPython 3.13 字节码

## License

MIT
