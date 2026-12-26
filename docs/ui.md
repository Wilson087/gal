# 用 JSON 和 Python 编写游戏界面

《春日来信》在 [game.toml](../game.toml) 中声明了[标题布局](../resources/ui/title.json)、[设置布局](../resources/ui/settings.json)、[存读档列表](../resources/ui/slots.json)、[确认弹窗](../resources/ui/confirm.json) 和一个 [项目扩展](../components/spring.py)。其他项目可以省略整个 `[ui]`，使用引擎提供的字典菜单，也可以只提供 JSON。

```toml
[ui]
title = "ui/title.json"
settings = "ui/settings.json"
slots = "ui/slots.json"
confirm = "ui/confirm.json"
module = "components/spring.py"
```

四个布局文件的路径均相对项目的 `resources/`，由资源管理器读取。`module` 相对项目根目录，必须是资源目录外的 Python 文件。**只运行可信项目**。启动项目会执行指定模块的顶层 Python 代码及其 `register(ui)`，具有游戏进程的权限。仅预览或构建 WPK 不会导入扩展。JSON 不能指定要导入的 Python 文件或执行代码字符串。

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
- 左上角为原点，向右、向下为正。尺寸支持数字逻辑像素和相对于父区域的百分比。第一版不做自动测量、裁剪或 CSS 级联；横向和纵向排列请显式提供子项宽度或高度。
- 内置组件有 `Container`、`Panel`、`Label`、`Image`、`Button`、`Slider` 和 `Toggle`。图片的 `src` 可为资源路径或候选路径数组，`fit` 支持 `cover` 和 `contain`。
- 内置布局有 `Absolute`（默认）、`Vertical`、`Horizontal`、`Grid` 和 `Stack`。网格按 `columns` 等分，叠放铺满容器。后绘制的可交互组件优先命中。
- 标题页提供 `title`、`subtitle`、`backgrounds`、`overlay` 四个绑定值。可用动作有 `new_game`、`load_game`、`cg_gallery`、`music_room`、`character_viewer`、`settings`、`quit`。提供 `id="notice"` 的 Label 可接收引擎短提示。
- 项目扩展文件在窗口初始化时执行一次。标题页和设置页各有一个运行实例，存读档与弹窗共用第三个实例。配置了项目布局的实例会各自调用一次 `register(ui)`。避免在注册回调中执行一次性的全局副作用。重新进入页面时会重新读取 JSON。编辑 Python 扩展后需重启。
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

用 `{"type":"Stepped"}` 替换容器的布局声明，子项设置为 `{"type":"RoundButton","props":{"text":"出发"},"events":{"click":"new_game"}}`。复杂组件可覆盖类方法 `from_dict(props)` 做转换或校验。Python 字典还可以直接传入组件类、布局类及事件函数。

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
