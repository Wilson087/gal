# 用 JSON 和 Python 编写游戏界面

《春日来信》在 [game.toml](../game.toml) 中声明了[标题布局](../resources/ui/title.json)、[设置布局](../resources/ui/settings.json)、[存读档列表](../resources/ui/slots.json)、[确认弹窗](../resources/ui/confirm.json)、[剧情对话框](../resources/ui/dialogue.json)、[剧情选项](../resources/ui/choices.json)、[历史回看](../resources/ui/backlog.json)、[音乐鉴赏](../resources/ui/music.json)、[CG 画廊](../resources/ui/cg.json)、[立绘鉴赏](../resources/ui/characters.json) 和一个 [项目扩展](../components/spring.py)。其他项目可以省略整个 `[ui]`，使用引擎提供的字典菜单，也可以只提供 JSON。

```toml
[ui]
title = "ui/title.json"
settings = "ui/settings.json"
slots = "ui/slots.json"
confirm = "ui/confirm.json"
dialogue = "ui/dialogue.json"
choices = "ui/choices.json"
backlog = "ui/backlog.json"
music = "ui/music.json"
cg = "ui/cg.json"
characters = "ui/characters.json"
module = "components/spring.py"
```

各布局文件的路径均相对项目的 `resources/`，由资源管理器读取。`module` 相对项目根目录，必须是资源目录外的 Python 文件。**只运行可信项目**。启动项目会执行指定模块的顶层 Python 代码及其 `register(ui)`，具有游戏进程的权限。仅预览或构建 WPK 不会导入扩展。JSON 不能指定要导入的 Python 文件或执行代码字符串。

## 一份只使用内置组件的布局

保存下面的内容到另一个项目的 `resources/ui/title.json`，并在它的 `[ui]` 中只配置 `title` 即可。

```json
{
  "styles": {
    "entry": {"height": 48, "radius": 18, "highlight": "#D45180"}
  },
  "root": {
    "type": "Panel",
    "style": {"background": "#DBEFF1"},
    "children": [
      {
        "type": "Label",
        "style": {"height": 120, "size": 28},
        "props": {"text": {"bind": "title"}}
      },
      {
        "type": "Container",
        "style": {"x": "35%", "y": 200, "width": "30%", "height": 168},
        "layout": {"type": "Vertical", "gap": 12},
        "props": {"keep_focus": true},
        "children": [
          {"type": "Button", "style": "entry", "props": {"text": "出发"}, "events": {"click": "new_game"}},
          {"type": "Button", "style": "entry", "props": {"text": "设置"}, "events": {"click": "settings"}},
          {"type": "Button", "style": {"extends": "entry", "foreground": "#904050"}, "props": {"text": "退出"}, "events": {"click": "quit"}}
        ]
      }
    ]
  }
}
```

- 可直接写一个根组件，也可使用 `styles` 和 `root`。只有容器可以指定 `layout` 和 `children`。按钮也是容器，可组合图像和文字。
- `style` 可写字典或同一文档内的样式名。`extends` 只做浅合并。四个布局属性为 `x`、`y`、`width` 和 `height`，默认分别是 0、0、100%、100%。其余样式传给组件构造函数，`props` 中的同名字段优先。
- 左上角为原点，向右、向下为正。尺寸支持数字逻辑像素和相对于父区域的百分比。滚动容器裁剪超出视口的内容。横向和纵向排列请显式提供子项宽度或高度。
- 内置组件有 `Container`、`Repeater`、`ScrollView`、`ScrollBar`、`VirtualList`、`Panel`、`Label`、`Image`、`Button`、`Slider` 和 `Toggle`。图片的 `src` 可为资源路径或候选路径数组，`fit` 支持 `cover` 和 `contain`。
- 内置布局有 `Absolute`（默认）、`Vertical`、`Horizontal`、`Grid` 和 `Stack`。网格按 `columns` 等分，叠放铺满容器。后绘制的可交互组件优先命中。
- 标题页提供 `title`、`subtitle`、`backgrounds`、`overlay` 四个绑定值。可用动作有 `new_game`、`load_game`、`cg_gallery`、`music_room`、`character_viewer`、`settings`、`quit`。提供 `id="notice"` 的 Label 可接收引擎短提示。
- 项目扩展文件在窗口初始化时执行一次。标题页、设置页、剧情对话框、剧情选项、历史回看和三个鉴赏页面各有一个运行实例，存读档与弹窗共用一个实例。配置了项目布局的实例会各自调用一次 `register(ui)`。避免在注册回调中执行一次性的全局副作用。重新进入页面时会重新读取 JSON。编辑 Python 扩展后需重启。
- `Panel` 的 `opacity` 控制自身底色的不透明度，范围为 0 到 255，不影响子组件。节点的 `visible` 和 `enabled` 支持布尔值或 `{"bind": "名称"}`。通过 `set_value` 改变这两个标志时，运行时重新布局并更新可交互区域。

## 设置分页

`[ui].settings` 可省略，此时使用引擎内置的 Python 字典布局。项目示例的渐变横幅 `Ribbon` 由 `components/spring.py` 注册。其他项目只需标准组件即可实现不带渐变的布局。

- 根容器的直接子项包含一个空的 `TabStrip` 和至少一个 `SettingsPage`。标签按页面出现顺序生成。增删、重排整个页面节点即可改变分页和键盘顺序，`TabStrip` 默认横向均分。
- `SettingsPage.props` 中的 `title`、`english` 和 `help` 分别对应中文标题、英文标题和帮助内容。`heading: false` 可隐藏内容区标题。帮助文字通过 `{"bind": "help"}` 更新。
- `Slider` 的 `value` 绑定 `overlay`、`skip_rate`、`speed`、`delay`、`opacity`、`master`、`bgm`、`voice` 或 `se`。取值范围默认为 0 到 1，其他范围使用 `limits.字段名`。例如下面的控件可放进页面的 children。

```json
{
  "type": "Slider",
  "id": "speed",
  "style": {"y": 128, "height": 50},
  "props": {
    "label": "文本速度",
    "value": {"bind": "speed"},
    "limits": {"bind": "limits.speed"},
    "unit": ""
  },
  "events": {"change": "preference"}
}
```

- `Toggle` 使用同样的 change 动作，value 绑定 `confirm.save`、`confirm.load`、`confirm.quick_save`、`confirm.quick_load`、`confirm.title`、`confirm.quit` 或 `confirm.reset`。程序侧推送值不会重复触发 change。
- `DialoguePreview` 绑定 `speaker`、`preview`、`opacity`，`KeyboardDiagram` 使用 `{"help":"help"}` 事件关联顶部提示。
- 按钮可绑定 `fullscreen`、`back`、`reset`、`title`、`quit`。根容器直属的 `id="return_title"` 控件只在剧情中显示。`back` 与 `fullscreen` 也可作为文字绑定。
- 可拖动组件设置 `draggable = True`，由 `press`、`drag`、`cancel_drag` 派发按下、拖动与释放事件。切页、卸载、失焦会释放捕获。需要连续悬停坐标的组件设置 `tracks_pointer = True` 并处理 `move` 和 `leave`。

## 存读档列表与确认弹窗

v3 的 `extra_data.preview` 仅供卡片显示，读档以独立的 `extra_data.identity` 核对节点。旧档仍按原有预览与位置校验，成功加载后提示验证局限。

`[ui].slots` 与 `[ui].confirm` 可单独省略。缺省页面使用 [内置字典](../src/graphics/slots_default.py)。两张布局复用同一模态层，同时只挂载其中一张，剧情在此期间暂停。

### 存档卡片

[slots.json](../resources/ui/slots.json) 提供 `title`、`page` 和 `message` 三个文字绑定。页码根据容量计算，在挂载后更新。翻页和退出使用 `previous`、`next`、`back` 动作。

- 布局包含一个没有子项的 `SlotGrid`，在其 `layout` 上配置网格列数与间距，`props.capacity` 决定每页槽位数，默认为 6。尾页自动填充不可交互的空位。调整容量不会改变存档编号。第 100 格对应后端的 0 号，快速存档独立存放。
- `props.card` 是每格重复构建的独立组件文档，可在内部定义自己的 `styles` 和 `root`。卡片共享整页的组件 ID 空间，重复模板里请省略固定 ID。每格可绑定 `number`、`time`、`preview` 和布尔值 `occupied`。损坏的存档仍属于已占用。
- 卡片的点击动作是 `choose`。内部的 `DeleteButton` 使用 `"visible": {"bind": "occupied"}` 和 `"events": {"click": "delete"}`，单独消费鼠标点击，不参加键盘导航。删除始终需要二次确认。

### 弹窗

[confirm.json](../resources/ui/confirm.json) 绑定 `title`、`question`、`info`、`warning` 和确认按钮的 `caption`。通过以下布尔值决定哪些组件显示。

| 绑定 | 显示条件 |
| --- | --- |
| `about` / `prompt` | 关于页 / 需要确认的对话框 |
| `normal` / `deleting` | 普通确认 / 删除确认 |
| `detailed` / `simple` | 有存档摘要 / 无存档摘要 |

取消或关闭用 `back`，确认用 `accept`。建议把取消按钮排在确认按钮之前，让第一次 Tab 选中取消。仅悬停时直接按回车会取消。覆盖、读取和删除普通存档时，若文件在确认期间被替换，操作会中止并刷新原页。

## 剧情对话框

`[ui].dialogue` 指向 [dialogue.json](../resources/ui/dialogue.json)。首次显示时挂载组件，连续对白复用这棵树。隐藏再恢复会重新读取布局，保留阅读进度。缺省布局见 [dialogue_default.py](../src/graphics/dialogue_default.py)。

| 绑定 | 含义 |
| --- | --- |
| `speaker` | 说话人，空姓名显示旁白 |
| `text` | 当前页已经打出的文字 |
| `font`、`size` | 引擎传入的字体和字号，可以用项目样式覆盖 |
| `finished` | 当前页是否显示完毕，供 `AdvanceMark` 显示继续提示 |
| `opacity` | 对话框底色的不透明度，整数 0 到 255，包含淡入和设置值 |
| `auto` | 是否自动阅读，可绑定 `ToolButton.active` |

- 正文使用 `id="body"` 的 `DialogueText`。按组件宽度与字号估算全角字符容量，`lines` 默认每页两行。页内使用实际字体按字符折行。修改字号或行数后，需要给正文和工具栏预留足够高度。普通 `Label` 可设 `wrap: true` 从上边缘换行，不自动分页。
- 加长台词跨页时，点击先补完本页，再翻到下一页。最后一页读完才推进剧本。回看和存档保留完整原句，存档检查点仍以整句为单位。
- 工具栏动作有 `save`、`load`、`auto`、`history`、`settings`、`hide`。坐标由布局决定。点击先交给选项，再检查工具栏，两者都未消费且没有分支等待时才推进正文。

## 剧情选项与重复模板

`[ui].choices` 指向 [choices.json](../resources/ui/choices.json)。`Repeater` 是内置容器，按 `items` 中的字典顺序重复构建独立的 `template` 组件文档，不能同时写 `children`。模板内可使用自己的 `styles` 和 `root`，请避免重复的固定 ID。行数发生变化时重新构建组件树。线性布局的 `center: true` 沿排列方向居中。

下面是使用普通按钮的最小选项布局。

```json
{
  "type": "Repeater",
  "style": {"x": "25%", "width": "50%"},
  "layout": {"type": "Vertical", "center": true, "gap": 14},
  "props": {
    "items": {"bind": "choices"},
    "template": {
      "type": "Button",
      "style": {"height": 54, "radius": 20},
      "props": {"text": {"bind": "text"}},
      "events": {"click": "select"}
    }
  }
}
```

每条选项包含 `index`（从 0 开始）、`text`、`font` 和 `size`。内置的 `ChoiceButton` 使用 `index` 错开入场时间，悬停动画不改变命中区域。选择动作 `select` 通过 `Repeater.index_of(event.target)` 找到对应的脚本选项，关闭界面后回传原索引和 tag。按键确认时如果没有焦点，第一次只会聚焦首项。鼠标可直接点击。

## 纵向滚动与历史回看

### ScrollView 和 ScrollBar

普通组件放入 `ScrollView` 即可纵向滚动。下例的视口高 96，三行加间距共高 184，可滚动 88 个逻辑像素。

```json
{
  "type": "ScrollView",
  "style": {"width": 400, "height": 96},
  "layout": {"type": "Vertical", "gap": 8},
  "props": {"step": 40, "start_at_end": false},
  "children": [
    {"type": "Button", "style": {"height": 56}, "props": {"text": "第一章"}},
    {"type": "Button", "style": {"height": 56}, "props": {"text": "第二章"}},
    {"type": "Button", "style": {"height": 56}, "props": {"text": "第三章"}},
    {"type": "ScrollBar", "style": {"width": 24, "minimum": 32, "accent": "#149BAF"}}
  ]
}
```

- `ScrollBar` 是可选的直属子项，靠右固定并预留宽度，内容未溢出时不绘制也不响应点击。支持点击轨道、拖动滑块和拖出视口后继续移动。最小滑块高度由 `minimum` 指定。
- `offset` 从顶部的 0 增大到 `maximum`。调用 `scroll_to(offset)` 会限制范围，位置改变时发送 `change`，事件的 `value` 是新偏移。下一次更新时同步布局。滚轮调用 `ui.scroll(x, y, dy)`，正值向上，内层到达边界后由外层继续处理。
- 视口的裁剪区域同时约束绘制、鼠标命中和键盘焦点。嵌套时取交集。自定义渲染器需接受 `sync(order, primitives, clip=None)` 的第三个参数，`clip` 是左上角逻辑坐标的 Rect。Pyglet 后端按实际帧缓冲和画布留边转换裁剪矩形。

### VirtualList

长列表用 `VirtualList`，与普通滚动区共用偏移、滚轮和滚动条接口。它使用 `items` 和 `template`，按记录顺序从上到下放置。相同高度用 `row_height`，不同高度可以通过 `height_key` 指定数据行中的数值字段。

```json
{
  "type": "VirtualList",
  "style": {"height": 240},
  "props": {
    "items": {"bind": "records"},
    "row_height": 52,
    "height_key": "height",
    "template": {
      "type": "Button",
      "props": {"text": {"bind": "name"}},
      "events": {"click": "pick"}
    }
  },
  "children": [{"type": "ScrollBar", "style": {"width": 24}}]
}
```

构建时传入 `records=[{"name": "序章"}, {"name": "第一章", "height": 64}]`，并先注册 `pick` 动作。处理点击时用 `view.index_of(event.target)` 获取原始数据索引。列表保留完整数据和累计高度索引，滚动时二分定位首行，组件池按可见行数增长并复用。自定义行组件需要用 `on_binding` 更新动态属性，模板内不要写重复的固定 ID。替换数据集或修改行高时重新构建列表。

### 回看页

`[ui].backlog` 指向 [backlog.json](../resources/ui/backlog.json)，省略时使用 [内置字典](../src/graphics/backlog.py)。根组件范围外的点击关闭回看。提供一个 `id="history"` 的滚动容器，示例使用 `VirtualList` 和 `start_at_end: true` 定位最新记录。

- 页面绑定有 `title`、`count`、`empty` 和 `entries`。行绑定有 `number`、`speaker`、`narrator`、`text`、`size`、`font` 和 `height`。默认行高按约 800 逻辑像素的正文宽度和全角字宽估算。大幅改变模板正文宽度或字体时应同步调整高度估算。
- `earliest`、`latest`、`back` 分别对应最早记录、最新记录和关闭。Home / End 跳转首尾，方向键和滚轮滚动，Page Up / Page Down 翻页。在最新位置再次按 Page Down 返回剧情。

## 音乐鉴赏

`[ui].music` 指向 [music.json](../resources/ui/music.json)，省略时使用 [内置字典](../src/graphics/music_default.py)。曲库仍来自 [data/music.json](../resources/data/music.json)，布局与音乐元数据分开维护。每首曲目提供 `title` 和相对资源目录的 `file`，可选的 `unlock_flag` 对应剧情中的解锁标志。省略或留空表示直接开放。未解锁项隐藏标题，上一首和下一首也跳过这些项。

- 列表使用 `id="tracks"` 的 `VirtualList`，其 `items` 绑定 `tracks`。行模板 `TrackButton` 的 `text`、`number`、`status` 分别绑定 `name`、`number`、`status`，节点 `enabled` 绑定 `unlocked`，点击动作是 `select`。
- 页面绑定 `count`、`title`、`hint`、`play`、`loop`、`playing`、`available`。项目扩展 `Vinyl` 根据 `playing` 启停唱片旋转。按钮动作有 `previous`、`play`、`next`、`stop`、`loop`。
- `SeekBar.value` 绑定 `progress`，节点 `enabled` 绑定 `seekable`。拖动时预览 `position`，放开后执行一次定位，失焦时取消未提交的位置。`duration` 为当前音源总时长。音量使用 `Slider`，其 `value` 和 `change` 事件都使用 `volume`，与设置页共享 BGM 音量。
- 空格播放或暂停，左右键切歌，Tab 和上下键移动焦点，Enter 确认，Page Up / Page Down 翻动曲目列表。Esc、右键或统一返回按钮离开。

通用虚拟列表提供 `update_row(index, **values)` 更新行数据，例如播放状态变化时只刷新对应条目。行高仍需在列表构建时确定。`reveal(index)` 会把指定行滚动到可见范围，已经完整可见的行保持原位。

## CG 画廊与立绘鉴赏

`[ui].cg` 和 `[ui].characters` 可以各自省略，此时使用 [内置字典](../src/graphics/gallery_default.py)。资产与解锁条件仍由 `resources/data/gallery.json` 和 `resources/data/characters.json` 定义。

- 画廊的 `cards` 是 `VirtualGrid`，按 `columns` 列、`gap` 列间距和 `row_height` 行高复用图片按钮。绑定 `items`，模板使用 `thumb`、`caption` 和 `unlocked`。未解锁项传入空图片路径。用 `open` 打开，`previous`、`next` 切图，`grid` 返回。页面绑定 `grid`、`full`、`multiple`、`count`、`title`、`hint` 及 `image`。
- 立绘页使用 `characters`、`variants` 两个同名列表和数据绑定。条目绑定 `label` 与 `selected`，动作分别为 `character` 和 `variant`。完整立绘单张显示，`portraits` 仍用于剧情表情映射。`capture` 在下一次绘制时把当前界面保存成运行目录下带微秒时间戳的 PNG。
- 两页共用 `id="viewer"` 的 `ImageViewer`，绑定 `src` 到 `image`。父容器可设 `clip_children: true`，`AspectRatio` 布局可通过 `ratio` 规定居中区域比例。滚轮在 1 至 4 倍间缩放，拖动平移，Home 或 `reset` 复位。左右键切图或切换差分。

## 自定义组件和布局

项目模块使用启动器提供的 `ui` 包。注册表属于当前运行实例。以下代码可以作为一个独立的扩展示例。

```python
from ui import Button, Layout, Rect, UIRuntime


class RoundButton(Button):
    def __init__(self, text: str):
        super().__init__(text=text, radius=20, highlight="#159DA8")


class Stepped(Layout):
    def calculate(self, bounds, children):
        return [
            Rect(bounds.x + i * 10, bounds.y + i * 56, 260, 44)
            for i in range(len(children))
        ]


def register(ui: UIRuntime) -> None:
    ui.components.register("RoundButton", RoundButton)
    ui.layouts.register("Stepped", Stepped)
    ui.actions.register("demo.log", lambda event: print(event.target.id))
```

用 `{"type":"Stepped"}` 替换容器的布局声明，子项设置为 `{"type":"RoundButton","props":{"text":"出发"},"events":{"click":"new_game"}}`。复杂组件可覆盖类方法 `from_dict(props)` 做转换或校验。容器还可以实现 `populate(self, build)`，在静态子节点构建完成后、挂载前通过 `self.add(build(模板字典, 绑定字典))` 追加动态子树。内置 `Repeater` 使用相同的接口。Python 字典还可以直接传入组件类、布局类及事件函数。

## 生命周期和绘制

运行时按树的顺序挂载、布局、更新和同步绘制，反序卸载。容器不应再调用子项的生命周期。布局策略接收可见子项的 Box，返回同样数量、同样顺序的绝对 Rect。

`draw()` 返回绘制指令序列，可用 `Fill`、`Text`、`Picture`、`Ellipse`、`Line` 和 `Polygon`。组件外观变化时设置 `self.dirty = True`。后端保留并复用绘制对象，统一转换坐标和处理高 DPI 字体。运行中使用 `set_value` 通知绑定属性，组件在 `on_binding` 中处理更新。尺寸、可见性和启用状态修改后调用 `relayout`，增删结构则重新挂载根组件。

鼠标悬停触发 `enter`、`leave`，点击或键盘确认触发 `click`。未消费的点击沿父节点向上传递。键盘按树顺序移动焦点。使用 `keep_focus` 可在穿过容器内的按钮间隙时维持焦点，空隙不会触发点击。

在仓库根目录运行以下示例可验证字典构建，不需要创建窗口。

```python
from src.ui import Button, MemoryRenderer, Rect, UIRuntime

ui = UIRuntime(MemoryRenderer())
root = ui.build({"type": Button, "props": {"text": "测试"},
                 "events": {"click": lambda event: print("clicked")}})
ui.show(root, Rect(0, 0, 320, 48))
ui.activate(80, 24)
ui.hide()
```

## 选择摘要、舞台与演出提示

- 项目可提供 `data/choices.json`，用选择编号查找短标题。读档列表和确认共用场景与标题，缺失时回退选择前一句。覆盖和读取时确认框附带上文，删除仍保留不可撤销警告。
- 对话框自动按钮的 `text` 可绑定 `auto_label`。选择期间显示「等待选择」，保留 `auto` 值。项目与默认布局均支持 `cue_label`，未配置演出时为空。
- `[cue:提示名]` 由 `data/cues.json` 提供句首的可选 `label`、`delay`（打字前等待秒数，上限 5）、`sound`（se 目录下的 WAV 文件名，不带扩展名）、`actor` 与 `x`（角色底边中心的相对横坐标，0 至 1）。`@se knock [take:door_out]` 优先播放独立舞台声源，资源缺失则回退原音效。快进不补播短音效。
- 演出提示不改变原有 v3 身份。新档的角色 `transform` 保存位置、旋转、比例、透明度和补间状态，内置线性与二次缓动可恢复。读回对白时保留存档姿态，不重新触发一次性提示。菜单与失焦冻结画面和舞台提示音，普通背景音乐继续。

## 长选项、已读与句中动作

- 项目和内置选择页用纵向 Repeater 与 ChoiceButton。长句保持字号，按字形宽度断行，超过安全高度时自动加滚动容器。移动键盘焦点时定位到对应按钮。回看在首次布局后根据正文列的实际宽度修正行高。选择后追加带 `kind="choice"` 的记录。
- 程序页的 `read_only_skip` 开关同时约束 Ctrl 与 F7，默认关闭。完整显示一句才记入已读，包括主动补完最后一页。回看和预览不标记。已读记录在选择、回标题和正常退出时写入玩家目录的 read.json。键由脚本路径、语义版本、所在标签、说话人、文本和同句出现序数组合生成，改版后采用保守的未读策略。
- 例子 `"录音里的我" "……{{hesitate}}收班费。{{stunned}}{{laugh}}"`。标记不进入正文和历史。名称对应 data/cues.json 中的条目，支持 actor、pose、x、sound、delay。相邻标记按顺序执行，停顿结束后再继续。手动补全会落实当前页剩余姿态，快进落实整句，均跳过未触发的短音效。原先的句尾 [pose:角色/表情] 仍在句首执行。
- `@scene 放送室 [fade:0]` 表示直切。可设 0 至 30 秒，省略时为 0.42 秒。快进直接显示目标场景。带句中标记的存档按句首位置恢复，保存已处理标记的数量，重读时抑制已经触发的一次性声音。不要在已发布的同一句中随意调换有声标记顺序。

## 回看重选

`BacklogViewer` 只向当前路径中仍有快照的选择行提供 `replayable=true`。行模板用该值控制「回到选择」按钮的 `visible`，点击动作是 `rewind`。历史列表复用组件时按实际数据索引取快照，正文给按钮留出宽度。页脚使用 `has_choices`、`counter` 绑定，`older` 和 `newer` 动作只定位文字。左右键逐处定位，Enter 请求确认，Esc 取消。确认面板共用 confirm.json，始终二次确认。

快照在选择出现时创建，选定后才出现在回看中。快照不复制完整历史，以该选择在历史里的位置取得前缀。确认成功后移除该位置及之后的旧快照，重新显示原选择。只有剧情变量、历史和舞台回退，已读、偏好、鉴赏与磁盘存档保留。配乐定位不受解码器支持时从头播放。新游戏、返回标题、成功读档均结束旧的回退链。载入的存档已有的历史可读，无法凭文本推断过去的状态。

## 第二封信的角色演出

`resources/data/cues.json` 中的句中动作支持 `x`（底边中心的画布比例）、`y`（从底边起的逻辑像素）、`zoom`（相对标准站姿的比例，0.25 至 2）、`opacity`（0 至 255）及 `duration`（0 至 5 秒）。示例 `{{sora_close}}` 同时改变角色距离和位置，插值结束和直接补完均以底边中心及显示高度结算。表情按 `characters.json` 的 `portraits` 查找。

续写时可在原文件末尾追加新章节，将旧结局的 `@end` 替换为 `@continue 新章节标签`。它在执行时等同于跳转，所有续章目标都必须位于追加区。执行器将第一处续章目标之前的续章指令还原为结束指令后，重算前篇的版本指纹及流程指纹。只有匹配该前篇的节点才使用这条兼容路径。当前支持一代前篇，保留未修改前篇的已读编号，不提供任意版本迁移。
