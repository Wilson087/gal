"""《春日来信》标题演出。仅使用公开的 UI 接口。"""
from collections.abc import Iterable, Sequence
from math import cos, exp, pi, sin

from ui import (Box, Button, Component, Ellipse, Fill, Layout, Primitive,
                Rect, Text, UIRuntime, color)

INK = color("#314667")
MUTED = color("#52728F")
PINK = color("#E45285")
SEA = color("#149BAF")
WHITE = color("#FFFFFF")


def enter(t: float) -> float:
    return 1 - (1 - min(1., max(0., t))) ** 3


def mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return (round(a[0]+(b[0]-a[0])*t), round(a[1]+(b[1]-a[1])*t), round(a[2]+(b[2]-a[2])*t))


class MenuColumn(Layout):
    """间距固定，按钮平分剩余高度，右边为悬停位移留白。"""

    def __init__(self, gap: int = 11, reserve: int = 15):
        self.gap, self.reserve = gap, reserve

    def calculate(self, bounds: Rect, children: Sequence[Box]) -> list[Rect]:
        n = len(children)
        height = (bounds.height - self.gap * (n-1)) / max(1, n)
        return [Rect(bounds.x, bounds.y + (height+self.gap)*i,
                     bounds.width-self.reserve, height) for i in range(n)]


class MenuButton(Button):
    def __init__(self, text: str, english: str, icon: str, shift: int = 15,
                 highlight: str = "#E45285", background: str = "#FFFFFF",
                 foreground: str = "#314667", size: int = 15):
        super().__init__(text, background, foreground, highlight, size=size)
        self.english, self.icon, self.shift = english, icon, shift
        self.hover = self.age = self.appear = self.delay = 0.

    def on_mount(self) -> None:
        self.hover = self.age = self.appear = 0.
        if self.parent:
            self.delay = self.parent.children.index(self) * .045

    def hit_test(self, x: float, y: float) -> bool:
        b = self.bounds
        return Rect(b.x, b.y, b.width+self.shift, b.height).contains(x, y)

    def update(self, dt: float) -> None:
        self.age += dt
        level = float(self.focused)
        hover = level + (self.hover - level) * exp((-16 if self.focused else -32) * dt)
        if abs(level - hover) < .002:
            hover = level
        appear = enter((self.age - self.delay) / .38)
        if (self.hover, self.appear) != (hover, appear):
            self.hover, self.appear = hover, appear
            self.dirty = True

    def draw(self) -> Iterable[Primitive]:
        b, t = self.bounds, self.hover
        x = round(b.x + self.shift*t - 44*(1-self.appear))
        y = b.y + b.height/2
        alpha = round((255 if self.enabled else 120) * self.appear)
        yield Fill(Rect(x, b.y+3, b.width, b.height), INK, b.height/2, round(34*self.appear))
        yield Fill(Rect(x, b.y, b.width, b.height), mix(self.background, self.highlight, t),
                   b.height/2, round((221+34*t)*self.appear))
        yield Text(self.text, x+64, y, mix(self.foreground, WHITE, t), self.size,
                   align="left", bold=True, opacity=alpha)
        yield Text(self.icon, x+32, y, mix(SEA, WHITE, t), 15, "Segoe MDL2 Assets", opacity=alpha)
        yield Text(self.english, x+b.width-23, y, mix(MUTED, WHITE, t), 10, "Segoe UI",
                   align="right", bold=True, opacity=alpha)


class Mist(Component):
    def __init__(self, opacity: float):
        super().__init__()
        self.opacity = opacity

    def on_binding(self, prop: str, value: object) -> None:
        if prop == "opacity" and isinstance(value, (float, int)):
            self.opacity = value

    def draw(self) -> Iterable[Primitive]:
        b = self.bounds
        yield Fill(b, WHITE, opacity=int(255*self.opacity))
        for n in range(48):
            yield Fill(Rect(b.x+b.width+n*6, b.y, 6, b.height), WHITE,
                       opacity=round(255*self.opacity*(1-n/48)**2))


class Petals(Component):
    def __init__(self, count: int = 23):
        super().__init__()
        self.age, self.count = 0., count

    def update(self, dt: float) -> None:
        self.age += dt
        self.dirty = True

    def draw(self) -> Iterable[Primitive]:
        b, t = self.bounds, self.age
        for i in range(self.count):
            phase = i*2.4 + t*(.7+i%4*.13)
            x = (i*273 + 42*sin(phase) - t*(19+i%6)) % (b.width+64) - 32
            y = (i*157 - t*(27+i%5*7)) % (b.height+60) - 30
            yield Ellipse(b.x+x, b.y+b.height-y, 4+i%6, 2+i%3, (255, 175+i%4*13, 209),
                          42*sin(phase)+t*31, round(135+85*cos(phase)))


class Logo(Component):
    def __init__(self, title: str, subtitle: str):
        super().__init__()
        self.title, self.subtitle = title, subtitle

    def draw(self) -> Iterable[Primitive]:
        cx, top = self.bounds.x + self.bounds.width/2, self.bounds.y
        if len(self.title) != 4:
            yield Text(self.title, cx, top+117, SEA, min(62,255/max(1,len(self.title))), "KaiTi", bold=True)
        else:
            for i, char in enumerate(self.title):
                x, y = cx+(-131,-48,34,120)[i], top+(120,129,112,105)[i]
                for dx, dy, rgb in [(0,5,(174,205,221)),(-3,0,WHITE),(3,0,WHITE),
                                    (0,-3,WHITE),(0,3,WHITE),(0,0,PINK if i < 2 else SEA)]:
                    yield Text(char, x+dx, y+dy, rgb, (76,59,70,74)[i], "KaiTi", bold=True)
        for x, y, r in [(cx-45, top+76, 10), (cx+169, top+139, 7)]:
            for i in range(5):
                angle = 2*pi*i/5
                yield Ellipse(x+r*cos(angle), y-r*sin(angle), r*.94, r*.61, (255,150,181), -72*i)
            yield Ellipse(x,y,r*.4,r*.4,(255,218,120))
        yield Text(self.subtitle, cx, top+192, INK, 12, "Georgia")
        for x in (cx-166, cx+125):
            yield Fill(Rect(x, top+191, 41, 1), PINK)


class FadeIn(Component):
    def __init__(self, duration: float = .65):
        super().__init__()
        self.age = 0.
        self.duration = duration

    def update(self, dt: float) -> None:
        if self.age < self.duration:
            self.age += dt
            self.dirty = True

    def draw(self) -> Iterable[Primitive]:
        if self.age < self.duration:
            yield Fill(self.bounds, WHITE, opacity=round(255*(1-enter(self.age/self.duration))))


class Ribbon(Component):
    """设置页的双色横幅。"""

    def __init__(self, start: str, end: str):
        super().__init__()
        self.start, self.end = color(start), color(end)

    def draw(self) -> Iterable[Primitive]:
        b = self.bounds
        for i in range(64):
            x = b.x + i*b.width/64
            yield Fill(Rect(x, b.y, b.width/64, b.height), mix(self.start, self.end, i/63))


class Vinyl(Component):
    """放送室封面上的唱片，播放时转动，暂停时保持角度。"""

    def __init__(self, playing: bool):
        super().__init__()
        self.playing = playing
        self.angle = 0.

    def on_binding(self, prop: str, value: object) -> None:
        if prop == "playing" and isinstance(value, bool):
            self.playing = value

    def update(self, dt: float) -> None:
        if self.playing:
            self.angle = (self.angle+dt*1.4) % (2*pi)
            self.dirty = True

    def draw(self) -> Iterable[Primitive]:
        b = self.bounds
        x, y, r = b.x+b.width/2, b.y+b.height/2, min(b.width, b.height)/2
        yield Ellipse(x, y+4, r, r, INK, opacity=60)
        yield Ellipse(x, y, r, r, WHITE)
        for i in range(13):
            radius = r*(.95-.046*i)
            yield Ellipse(x, y, radius, radius, (43, 58, 87) if i%2 == 0 else (54, 74, 103))
        for side in (1, -1):
            a = self.angle + (pi if side < 0 else 0)
            yield Ellipse(x+.65*r*cos(a), y+.65*r*sin(a), r*.24, r*.065, WHITE, a*180/pi, 48)
        yield Ellipse(x, y, r*.39, r*.39, PINK)
        for i in range(5):
            a = self.angle+i*2*pi/5
            yield Ellipse(x+.18*r*cos(a), y+.18*r*sin(a), r*.124, r*.077, WHITE, a*180/pi, 212)
        yield Ellipse(x, y, r*.055, r*.055, INK)


def register(ui: UIRuntime) -> None:
    ui.layouts.register("MenuColumn", MenuColumn)
    for cls in (Mist, Petals, Logo, MenuButton, FadeIn, Ribbon, Vinyl):
        ui.components.register(cls.__name__, cls)
