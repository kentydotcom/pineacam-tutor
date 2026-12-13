#!/usr/bin/env python3
"""Generate test pages (PIL): printed quadratic, physics word problem, Chinese physics problem,
and a handwritten-style worked attempt with a DELIBERATE sign error.   python3 tests/make_samples.py [outdir]"""
import os
import random
import sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "samples")
os.makedirs(out, exist_ok=True)


def font(paths, size):
    for p in paths:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                pass
    return ImageFont.load_default()


SANS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf"]
CJK = ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/maixapp/share/font/SourceHanSansCN-Regular.otf",
       "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"]
HAND = ["/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Italic.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf"]


def wrap(d, text, f, width):
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur); cur = ""; continue
        if d.textlength(cur + ch, font=f) > width and cur:
            if " " in cur and ch != " " and not (ord(ch) > 0x2e80):
                head, _, tail = cur.rpartition(" ")
                lines.append(head); cur = tail + ch
            else:
                lines.append(cur); cur = ch
        else:
            cur += ch
    lines.append(cur)
    return lines


def page(name, blocks, w=1280, h=960, paper=(250, 248, 240), seed=1, skew=0.0):
    random.seed(seed)
    im = Image.new("RGB", (w, h), paper)
    d = ImageDraw.Draw(im)
    y = 70
    for text, fp, size, color, jitter in blocks:
        f = font(fp, size)
        for line in wrap(d, text, f, w - 140):
            x = 70 + (random.randint(-3, 3) if jitter else 0)
            d.text((x, y + (random.randint(-3, 3) if jitter else 0)), line, font=f, fill=color)
            y += int(size * 1.45)
        y += int(size * 0.6)
    if skew:
        im = im.rotate(skew, resample=Image.BICUBIC, fillcolor=(90, 90, 95))
    im = im.filter(ImageFilter.GaussianBlur(0.6))
    p = os.path.join(out, name)
    im.save(p, quality=90)
    print(p)


BLACK, BLUE = (20, 20, 20), (25, 40, 150)
page("quadratic.jpg", [("Problem 3", SANS, 34, BLACK, False),
                       ("Solve the equation  x^2 - 5x + 6 = 0  and find both roots.", SANS, 46, BLACK, False)], seed=1)
page("physics.jpg", [("Physics - Kinematics", SANS, 34, BLACK, False),
                     ("A ball is thrown straight up from the ground at 20 m/s. Taking g = 10 m/s^2 and ignoring air resistance, "
                      "find (a) the maximum height it reaches and (b) the total time it is in the air.", SANS, 42, BLACK, False)], seed=2, skew=1.5)
page("physics_zh.jpg", [("物理 · 匀变速直线运动", CJK, 34, BLACK, False),
                        ("一辆汽车以 36 km/h 的速度行驶，刹车后以 2 m/s^2 的加速度做匀减速直线运动，求刹车后 6 s 内汽车的位移。", CJK, 44, BLACK, False)], seed=3)
# worked attempt for the quadratic with a deliberate error (sign mistake when factoring)
page("attempt_quadratic_wrong.jpg", [("x^2 - 5x + 6 = 0", HAND, 64, BLUE, True),
                                     ("(x + 2)(x + 3) = 0", HAND, 64, BLUE, True),
                                     ("x = -2  or  x = -3", HAND, 64, BLUE, True),
                                     ("Answer: x = -2, x = -3", HAND, 64, BLUE, True)], seed=4)
page("attempt_quadratic_right.jpg", [("x^2 - 5x + 6 = 0", HAND, 64, BLUE, True),
                                     ("(x - 2)(x - 3) = 0", HAND, 64, BLUE, True),
                                     ("x = 2  or  x = 3", HAND, 64, BLUE, True)], seed=5)
