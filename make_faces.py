"""Make the 17 SHARO faces from sharo.png (run: python make_faces.py).

Faces are drawn on the dark visor. The book and thumbs up are removed and the arms
hang down (clean_body). Set HEAD_ONLY = True to keep only the head.
Output: faces/<emotion>.png
"""
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
CYAN = (70, 215, 255, 255)
WHITE = (235, 250, 255, 255)
VISOR = (6, 5, 22, 255)
CENTRE = (332, 218)   # middle of the visor
HEAD_ONLY = False
HEAD_BOX = (0, 0, 620, 425)   # helmet and headphones, cut at the neck
TILT = 14             # the head is tilted, so the face layer is rotated
GAP = 86              # eye distance from the centre


def eye(d, x, y, kind, side):
    """Draw one eye at (x, y). side is -1 for left, +1 for right."""
    if kind == "open":
        d.ellipse([x - 28, y - 31, x + 28, y + 31], fill=CYAN)
    elif kind == "big":
        d.ellipse([x - 36, y - 40, x + 36, y + 40], fill=CYAN)
    elif kind == "scared":
        d.ellipse([x - 36, y - 40, x + 36, y + 40], fill=CYAN)
        d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=VISOR)
    elif kind == "shine":
        d.ellipse([x - 32, y - 36, x + 32, y + 36], fill=CYAN)
        d.ellipse([x - 4, y - 24, x + 14, y - 6], fill=WHITE)
    elif kind == "happy":
        d.arc([x - 32, y - 20, x + 32, y + 30], 200, 340, fill=CYAN, width=15)
    elif kind == "closed":
        d.arc([x - 32, y - 34, x + 32, y + 16], 20, 160, fill=CYAN, width=14)
    elif kind == "flat":
        d.line([(x - 30, y), (x + 30, y)], fill=CYAN, width=14)
    elif kind == "squint":
        d.line([(x - 32, y + 12), (x + 32, y - 12)], fill=CYAN, width=16)
    elif kind == "half":
        d.ellipse([x - 28, y - 31, x + 28, y + 31], fill=CYAN)
        d.rectangle([x - 34, y - 40, x + 34, y - 2], fill=VISOR)
    elif kind in ("angry", "sad"):
        d.ellipse([x - 28, y - 31, x + 28, y + 31], fill=CYAN)
        inner = -side if kind == "angry" else side   # which side the lid is high
        d.polygon([(x - 36, y - 40), (x + 36, y - 40), (x + 36 * inner, y + 4)], fill=VISOR)
    elif kind == "squeeze":
        d.line([(x - 26 * side, y - 26), (x + 26 * side, y), (x - 26 * side, y + 26)],
               fill=CYAN, width=14, joint="curve")
    elif kind == "heart":
        d.ellipse([x - 30, y - 26, x, y + 4], fill=CYAN)
        d.ellipse([x, y - 26, x + 30, y + 4], fill=CYAN)
        d.polygon([(x - 29, y - 2), (x + 29, y - 2), (x, y + 32)], fill=CYAN)
    elif kind == "star":
        d.polygon([(x, y - 38), (x + 11, y - 11), (x + 38, y - 11), (x + 16, y + 6),
                   (x + 24, y + 34), (x, y + 17), (x - 24, y + 34), (x - 16, y + 6),
                   (x - 38, y - 11), (x - 11, y - 11)], fill=CYAN)


def mouth(d, kind, x=CENTRE[0], y=CENTRE[1] + 62):
    if kind == "smile":
        d.arc([x - 28, y - 22, x + 28, y + 14], 20, 160, fill=CYAN, width=9)
    elif kind == "grin":
        d.pieslice([x - 34, y - 22, x + 34, y + 30], 0, 180, fill=CYAN)
    elif kind == "frown":
        d.arc([x - 26, y - 4, x + 26, y + 30], 200, 340, fill=CYAN, width=9)
    elif kind == "flat":
        d.line([(x - 22, y + 4), (x + 22, y + 4)], fill=CYAN, width=9)
    elif kind == "slant":
        d.line([(x - 22, y + 10), (x + 22, y - 2)], fill=CYAN, width=9)
    elif kind == "o":
        d.ellipse([x - 13, y - 12, x + 13, y + 16], outline=CYAN, width=8)
    elif kind == "wave":
        d.line([(x - 30, y + 4), (x - 15, y - 6), (x, y + 6), (x + 15, y - 6), (x + 30, y + 4)],
               fill=CYAN, width=8, joint="curve")
    elif kind == "zigzag":
        d.line([(x - 30, y), (x - 15, y + 12), (x, y - 2), (x + 15, y + 12), (x + 30, y)],
               fill=CYAN, width=8, joint="curve")
    elif kind == "smirk":
        d.arc([x - 22, y - 16, x + 34, y + 14], 20, 150, fill=CYAN, width=9)


# emotion: (left eye, right eye, mouth, extras)
FACES = {
    "Confused": ("open", "squint", "wave", ""),
    "Curious": ("open", "big", "o", ""),
    "Doubtful": ("flat", "open", "slant", ""),
    "Thinking": ("open", "closed", "flat", "dots"),
    "Surprise": ("big", "big", "o", ""),
    "Sad": ("sad", "sad", "frown", "tear"),
    "Angry": ("angry", "angry", "frown", "anger"),
    "Fear": ("scared", "scared", "wave", "sweat"),
    "Frustrated": ("squeeze", "squeeze", "zigzag", ""),
    "Bored": ("half", "half", "flat", ""),
    "Excited": ("star", "star", "grin", ""),
    "Pride": ("half", "half", "smirk", ""),
    "Hope": ("shine", "shine", "smile", ""),
    "Grateful": ("heart", "heart", "smile", ""),
    "Determined": ("angry", "angry", "flat", ""),
    "Calm": ("closed", "closed", "smile", ""),
}


def extras(d, kind):
    cx, cy = CENTRE
    if kind == "dots":
        for i in range(3):
            d.ellipse([cx + 120 + i * 24, cy - 92, cx + 134 + i * 24, cy - 78], fill=WHITE)
    elif kind == "tear":
        d.ellipse([cx - GAP - 10, cy + 40, cx - GAP + 10, cy + 74], fill=WHITE)
    elif kind == "sweat":
        d.polygon([(cx + GAP + 52, cy - 70), (cx + GAP + 40, cy - 40), (cx + GAP + 64, cy - 40)],
                  fill=WHITE)
    elif kind == "anger":
        d.line([(cx + 128, cy - 96), (cx + 160, cy - 80)], fill=WHITE, width=7)
        d.line([(cx + 160, cy - 96), (cx + 128, cy - 80)], fill=WHITE, width=7)


def make(name, base):
    left, right, mouth_kind, extra = FACES[name]
    cover = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(cover)
    for x, y in ((246, 240), (419, 196)):
        d.ellipse([x - 82, y - 66, x + 82, y + 66], fill=VISOR)
    face = Image.alpha_composite(base, cover.filter(ImageFilter.GaussianBlur(5)))

    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    eye(d, CENTRE[0] - GAP, CENTRE[1], left, -1)
    eye(d, CENTRE[0] + GAP, CENTRE[1], right, 1)
    mouth(d, mouth_kind)
    extras(d, extra)
    layer = layer.rotate(TILT, center=CENTRE, resample=Image.BICUBIC)
    glow = layer.filter(ImageFilter.GaussianBlur(9))
    return Image.alpha_composite(Image.alpha_composite(face, glow), layer)


def clean_body(base, arms=True):
    """Remove the book and the thumbs up, then draw two plain arms hanging down."""
    alpha = base.getchannel("A")
    d = ImageDraw.Draw(alpha)
    d.polygon([(55, 480), (150, 440), (262, 418), (300, 430), (352, 640), (345, 660), (240, 705),
               (205, 712), (120, 700), (70, 610)], fill=0)
    d.rectangle([40, 560, 222, 715], fill=0)
    d.polygon([(528, 330), (690, 330), (700, 560), (560, 572), (528, 540)], fill=0)
    d.rectangle([620, 235, 751, 365], fill=0)
    body = base.copy()
    body.putalpha(alpha)
    over = Image.new("RGBA", base.size, (0, 0, 0, 0))
    o = ImageDraw.Draw(over)
    out, fill, light = (6, 5, 16, 255), (26, 22, 44, 255), (40, 34, 66, 255)
    o.polygon([(286, 430), (372, 430), (372, 640), (330, 668), (296, 610)],
              fill=(12, 10, 22, 255), outline=out)

    def arm(points, neon, side):
        o.line(points, fill=out, width=72, joint="curve")
        o.line(points, fill=fill, width=58, joint="curve")
        o.line([(x - side * 14, y) for x, y in points], fill=light, width=14, joint="curve")
        o.line([(x + side * 23, y) for x, y in points], fill=neon, width=6, joint="curve")
        for x, y in (points[0], points[-1]):
            o.ellipse([x - 36, y - 36, x + 36, y + 36], fill=out)
            o.ellipse([x - 29, y - 29, x + 29, y + 29], fill=fill)
        x, y = points[-1][0], points[-1][1] + 30
        o.ellipse([x - 42, y - 42, x + 42, y + 42], fill=out)
        o.ellipse([x - 36, y - 36, x + 36, y + 36], fill=fill)
        o.ellipse([x - 26, y - 28, x - 8, y - 12], fill=light)

    if arms:
        arm([(318, 455), (282, 545), (274, 622)], (150, 90, 255, 255), -1)
        arm([(512, 455), (552, 545), (560, 622)], (70, 140, 255, 255), 1)
    return Image.alpha_composite(body, over)


def puppet_body(raw):
    """Body without head and arms: the moving parts are drawn separately (puppet.py)."""
    body = clean_body(raw, arms=False)
    ImageDraw.Draw(body).rectangle([0, 0, body.width, 392], fill=(0, 0, 0, 0))
    return body


def finish(image):
    """Keep only the head when HEAD_ONLY, with a soft fade where the neck is cut."""
    if not HEAD_ONLY:
        return image
    head = image.crop(HEAD_BOX)
    ImageDraw.Draw(head).rectangle([540, 325, 620, 425], fill=(0, 0, 0, 0))  # thumb tip
    fade = Image.linear_gradient("L").resize((head.width, 45)).transpose(Image.FLIP_TOP_BOTTOM)
    mask = Image.new("L", head.size, 255)
    mask.paste(fade, (0, head.height - 45))
    head.putalpha(ImageChops.multiply(head.getchannel("A"), mask))
    return head


def main():
    raw = Image.open(os.path.join(HERE, "sharo.png")).convert("RGBA")
    os.makedirs(os.path.join(HERE, "parts"), exist_ok=True)
    puppet_body(raw).save(os.path.join(HERE, "parts", "body.png"))
    base = clean_body(raw)
    os.makedirs(os.path.join(HERE, "faces"), exist_ok=True)
    finish(base).save(os.path.join(HERE, "faces", "Happy.png"))
    for name in FACES:
        finish(make(name, base)).save(os.path.join(HERE, "faces", f"{name}.png"))
    print("faces:", len(os.listdir(os.path.join(HERE, "faces"))))


if __name__ == "__main__":
    main()
