"""Framing -> camera pose. A camera is described by what it frames, not by coordinates.

framing = {subject box, fill, azimuth, elevation, screen_x, focal_mm}
  fill       fraction of the frame height the subject's bounding sphere covers (0.2 wide ... 0.9 close)
  azimuth    degrees around the subject, 0 = camera on +Z (the door side) looking toward -Z, +90 = camera on +X
  elevation  degrees above the subject centre (negative = low angle)
  screen_x   where the subject centre sits horizontally, -1 left edge .. 0 centre .. +1 right edge
Sensor: 36 mm wide, 16:9 frame (the Blender backend uses the same).
"""
import math

SENSOR_W, ASPECT = 36.0, 16 / 9


def fovs(focal_mm):
    sensor_h = SENSOR_W / ASPECT
    return 2 * math.atan(SENSOR_W / 2 / focal_mm), 2 * math.atan(sensor_h / 2 / focal_mm)


def solve(box, fill, azimuth, elevation, focal_mm, screen_x=0.0):
    """Return (camera position, look-at point) in scene coordinates."""
    lo, hi = box
    centre = [(lo[i] + hi[i]) / 2 for i in range(3)]
    radius = 0.5 * math.dist(lo, hi)
    hfov, vfov = fovs(focal_mm)
    dist = radius / math.tan(vfov * fill / 2)
    az, el = math.radians(azimuth), math.radians(elevation)
    d = [math.sin(az) * math.cos(el), math.sin(el), math.cos(az) * math.cos(el)]
    cam = [centre[i] + dist * d[i] for i in range(3)]
    # put the subject at screen_x by turning the view: the look-at point moves sideways along the camera's right
    off = math.tan(screen_x * hfov / 2) * dist
    right = [math.cos(az), 0.0, -math.sin(az)]
    look = [centre[i] - off * right[i] for i in range(3)]
    return cam, look


def project(cam, look, focal_mm, point):
    """Screen coordinates (-1..1, -1..1, depth) of a point; |x|,|y| <= 1 means inside the frame."""
    hfov, vfov = fovs(focal_mm)
    f = [look[i] - cam[i] for i in range(3)]
    n = math.sqrt(sum(v * v for v in f))
    f = [v / n for v in f]
    r = [-f[2], 0.0, f[0]]  # right = forward x up(0, 1, 0)
    rn = math.sqrt(sum(v * v for v in r)) or 1.0
    r = [v / rn for v in r]
    u = [r[1] * f[2] - r[2] * f[1], r[2] * f[0] - r[0] * f[2], r[0] * f[1] - r[1] * f[0]]
    p = [point[i] - cam[i] for i in range(3)]
    depth = sum(p[i] * f[i] for i in range(3))
    if depth <= 1e-6:
        return None
    x = sum(p[i] * r[i] for i in range(3)) / depth / math.tan(hfov / 2)
    y = sum(p[i] * u[i] for i in range(3)) / depth / math.tan(vfov / 2)
    return x, y, depth
