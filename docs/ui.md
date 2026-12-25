# 用 JSON 和 Python 编写标题界面

《春日来信》在 [game.toml](../game.toml) 中声明了一份 [布局文件](../resources/ui/title.json) 和一个 [项目扩展](../components/spring.py)。其他项目可以省略整个 `[ui]`，使用引擎提供的字典菜单，也可以只提供 JSON。

```toml
[ui]
title = "ui/title.json"
module = "components/spring.py"
```

`title` 相对项目的 `resources/`，由资源管理器读取。`module` 相对项目根目录，必须是资源目录外的 Python 文件。**只运行可信项目**。启动项目会执行指定模块的顶层 Python 代码及其 `register(ui)`，具有游戏进程的权限。仅预览或构建 WPK 不会导入扩展。JSON 不能指定要导入的 Python 文件或执行代码字符串。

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
- 内置组件有 `Container`、`Panel`、`Label`、`Image`、`Button`。图片的 `src` 可为资源路径或候选路径数组，`fit` 支持 `cover` 和 `contain`。
- 内置布局有 `Absolute`（默认）、`Vertical`、`Horizontal`、`Grid` 和 `Stack`。网格按 `columns` 等分，叠放铺满容器。后绘制的可交互组件优先命中。
- 标题页提供 `title`、`subtitle`、`backgrounds`、`overlay` 四个绑定值。可用动作有 `new_game`、`load_game`、`cg_gallery`、`music_room`、`character_viewer`、`settings`、`quit`。提供 `id="notice"` 的 Label 可接收引擎短提示。
- 项目扩展在窗口初始化时注册一次。重新进入标题页会重新读取 JSON。编辑 Python 扩展后需重启。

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

`draw()` 返回绘制指令序列，可用 `Fill`、`Text`、`Picture` 和 `Ellipse`。组件外观变化时设置 `self.dirty = True`。后端保留并复用绘制对象，统一转换坐标和处理高 DPI 字体。运行中使用 `set_value` 通知绑定属性，组件在 `on_binding` 中处理更新。尺寸、可见性和启用状态修改后调用 `relayout`，增删结构则重新挂载根组件。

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
