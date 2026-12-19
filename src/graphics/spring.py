"""春日主题共用色板与按秒计算的缓动。"""
from math import exp

INK = (49, 70, 103)
MUTED = (82, 114, 143)
PINK = (228, 82, 133)
SEA = (20, 155, 175)
PAPER = (255, 253, 252)
WHITE = (255, 255, 255)


def enter(t: float) -> float:
    return 1 - (1 - max(0.0, min(1.0, t))) ** 3


def approach(value: float, active: bool, dt: float) -> float:
    target = float(active)
    result = target + (value - target) * exp(-16 * dt)
    return target if abs(target - result) < 0.002 else result


def tint(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return (round(a[0] + (b[0] - a[0]) * t),
            round(a[1] + (b[1] - a[1]) * t),
            round(a[2] + (b[2] - a[2]) * t))
