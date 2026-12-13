"""Tiny 3x3 / vector helpers (pure Python, so the compiler runs anywhere; Blender only receives the results)."""
import math


def rx(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return ((1, 0, 0), (0, c, -s), (0, s, c))


def ry(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return ((c, 0, s), (0, 1, 0), (-s, 0, c))


def rz(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return ((c, -s, 0), (s, c, 0), (0, 0, 1))


def mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def apply(m, v):
    return tuple(sum(m[i][k] * v[k] for k in range(3)) for i in range(3))


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def scale(a, s):
    return tuple(x * s for x in a)


def norm(a):
    n = math.sqrt(sum(x * x for x in a)) or 1.0
    return tuple(x / n for x in a)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


I3 = ((1, 0, 0), (0, 1, 0), (0, 0, 1))


def flat(m, p):
    """Row-major 3x3 + translation as 12 floats (what the track stores per part)."""
    return [round(v, 5) for row in m for v in row] + [round(v, 5) for v in p]


def ease(u, kind="smooth"):
    u = min(1.0, max(0.0, u))
    if kind == "linear":
        return u
    if kind == "fast":  # strikes: most of the travel early, then settle
        return 1 - (1 - u) ** 3
    if kind == "slow":  # wind-ups: start slow
        return u ** 2
    if kind == "hold":
        return 0.0 if u < 1 else 1.0
    return u * u * (3 - 2 * u)
