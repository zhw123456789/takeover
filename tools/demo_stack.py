"""Vertical 'render over blockout' stack (the X layout): top half = the finished render (until it exists: the white-box
cut), bottom half = the synchronised multi-camera blockout, a shared clock between them. Reusable by any demo:

    from tools.demo_stack import stack_video
    stack_video(out_mp4, n, top(i) -> PIL image, bottom(i) -> PIL image, clock(i) -> str,
                top_tag="AI RENDER (coming)", bottom_tag="ONE BLOCKOUT · 9 CAMERAS · SAME SECOND", size=(1080, 1350))

Both halves are fitted 16:9 into the width; corner tags sit inside each half; the band between them shows clock(i).
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools.demo_compose import font, to_mp4  # noqa: E402


def tag(d, xy, text, size=26, fg=(15, 15, 15), bg=(255, 216, 74)):
    f = font(size)
    l, t, r, b = d.textbbox(xy, text, font=f)
    d.rectangle([l - 10, t - 7, r + 10, b + 7], fill=bg)
    d.text(xy, text, fill=fg, font=f)


def stack_frame(top, bottom, clock, top_tag, bottom_tag, size=(1080, 1350), top_note=""):
    W, H = size
    hh = W * 9 // 16
    band = H - 2 * hh
    img = Image.new("RGB", size, (8, 8, 8))
    y_top, y_bot = band // 4, H - hh - band // 4
    img.paste(top.convert("RGB").resize((W, hh), Image.LANCZOS), (0, y_top))
    img.paste(bottom.convert("RGB").resize((W, hh), Image.LANCZOS), (0, y_bot))
    d = ImageDraw.Draw(img)
    tag(d, (24, y_top + 20), top_tag)
    if top_note:
        d.text((24, y_top + 64), top_note, fill=(235, 235, 235), font=font(20), stroke_width=2, stroke_fill=(0, 0, 0))
    tag(d, (24, y_bot + hh - 58), bottom_tag, 24, fg=(255, 255, 255), bg=(20, 20, 20))
    d.text((W // 2, (y_top + hh + y_bot) // 2), clock, fill=(255, 255, 255), font=font(34, mono=True), anchor="mm")
    return img


def stack_video(out_mp4, n, top, bottom, clock, top_tag="AI RENDER (coming)", bottom_tag="ONE BLOCKOUT · SAME SECOND",
                size=(1080, 1350), fps=24, workdir=None, top_note="white-box cut shown until the render exists"):
    from tools.demo_grid import fresh
    wd = fresh(Path(workdir or Path(out_mp4).parent / "_stack"))
    for i in range(n):
        stack_frame(top(i), bottom(i), clock(i), top_tag, bottom_tag, size, top_note).save(wd / f"{i:06d}.png", compress_level=1)
    return to_mp4(wd, Path(out_mp4), fps)
