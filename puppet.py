"""2D puppet animation for SHARO: a moving body, arms with simple inverse kinematics,
a head that tilts, nine gestures, neon dialogue boxes and a circuit-board background.

This is a 2D cut-out puppet built from the mascot image, not a real 3D model.
"""
import math
import os
import random
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1080, 1920

# ---------- rig ----------
SCALE = 0.70                      # source image (751 x 1001) to video pixels
MARGIN = 150                      # room around the figure for raised arms and tilt
SHOULDER = {"L": (312, 458), "R": (520, 458)}   # in source pixels
UPPER, FORE = 118, 112
NECK = (350, 412)
FEET = (375, 985)
STAND = (292, 1700)               # where the feet stand in the video
REST = {"L": (282, 672), "R": (550, 672)}
OUT, FILL, LIGHT = (6, 5, 16, 255), (26, 22, 44, 255), (44, 38, 72, 255)
NEON = {"L": (150, 90, 255, 255), "R": (70, 140, 255, 255)}
GESTURES = ("idle", "asking", "explaining", "thinking", "confused", "excited",
            "surprised", "listening", "waving")
BLEND = 0.4                       # seconds to move from one gesture to the next


def smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def ik(shoulder, target, side):
    """Elbow position for a two-bone arm that reaches `target` as well as it can."""
    sx, sy = shoulder
    dx, dy = target[0] - sx, target[1] - sy
    reach = max(abs(UPPER - FORE) + 1, min(math.hypot(dx, dy), UPPER + FORE - 1))
    base = math.atan2(dy, dx)
    bend = math.acos(max(-1, min(1, (UPPER ** 2 + reach ** 2 - FORE ** 2) / (2 * UPPER * reach))))
    best = None
    for sign in (1, -1):
        angle = base + sign * bend
        elbow = (sx + UPPER * math.cos(angle), sy + UPPER * math.sin(angle))
        score = elbow[1] + 0.6 * (elbow[0] - sx) * (1 if side == "R" else -1)  # elbow low and outside
        if best is None or score > best[0]:
            best = (score, elbow)
    elbow = best[1]
    hand = (sx + dx * reach / max(1, math.hypot(dx, dy)), sy + dy * reach / max(1, math.hypot(dx, dy)))
    return elbow, hand


# ---------- gestures: pure functions of time ----------

def gesture_params(name, t):
    s = math.sin
    p = {"lx": REST["L"][0], "ly": REST["L"][1], "rx": REST["R"][0], "ry": REST["R"][1],
         "dy": 3 * s(2 * t), "tilt": 0.0, "head": 2 * s(1.1 * t), "head_dy": 0.0}
    if name == "asking":
        p.update(rx=690 + 6 * s(3 * t), ry=405 + 6 * math.cos(3 * t), head=-9, tilt=-3)
    elif name == "explaining":
        p.update(rx=590 + 30 * math.cos(3 * t), ry=560 + 30 * s(3 * t),
                 lx=240 + 20 * math.cos(2.4 * t + 2), ly=590 + 20 * s(2.4 * t + 2),
                 head=3 * s(1.5 * t), dy=2 * s(3 * t))
    elif name == "thinking":
        p.update(rx=428, ry=452 + 3 * s(2 * t), lx=392, ly=628, head=8, tilt=2)
    elif name == "confused":
        p.update(lx=215, ly=545 + 10 * s(2 * t), rx=620, ry=545 + 10 * s(2 * t + 1),
                 dy=-6, head=9 * s(2 * t), tilt=2 * s(2 * t + 1))
    elif name == "excited":
        p.update(lx=125, ly=345 + 25 * s(6 * t), rx=700, ry=345 + 25 * s(6 * t + math.pi),
                 dy=-18 * abs(s(3 * t)), head=5 * s(3 * t))
    elif name == "surprised":
        p.update(lx=140, ly=440, rx=705, ry=440, dy=-8, tilt=5, head=4)
    elif name == "listening":
        p.update(lx=398, ly=612, rx=468, ry=612, head=7, tilt=1)
    elif name == "waving":
        p.update(rx=700 + 40 * s(8 * t), ry=350 + 10 * math.cos(8 * t), head=-5,
                 dy=2.5 * s(4 * t))
    return p


def blended(prev, name, since, t):
    """Parameters while moving from gesture `prev` to `name`, `since` seconds after the switch."""
    amount = smooth(since / BLEND)
    a, b = gesture_params(prev, t), gesture_params(name, t)
    return {key: a[key] + (b[key] - a[key]) * amount for key in a}


EMOTION_GESTURE = {
    "Confused": "confused", "Curious": "asking", "Doubtful": "thinking", "Thinking": "thinking",
    "Surprise": "surprised", "Fear": "surprised", "Sad": "idle", "Bored": "idle",
    "Angry": "explaining", "Frustrated": "confused", "Happy": "excited", "Excited": "excited",
    "Pride": "explaining", "Hope": "excited", "Grateful": "excited", "Determined": "explaining",
    "Calm": "idle",
}


def schedule(story, scenes):
    """[(start time, gesture, SHARO is speaking)] built from who says what and the emotions."""
    plan, count = [(0.0, "idle", False)], len(scenes)
    flat = [(i, item) for i, scene in enumerate(scenes) for item in scene["lines"]]
    for position, (index, item) in enumerate(flat):
        emotion = story["emotion_start"] if index < count / 2 else story["emotion_end"]
        if item["speaker"] == "SHARO":
            if not any(later["speaker"] == "SHARO" for _, later in flat[position + 1:]):
                gesture = "waving"
            elif item["text"].rstrip().endswith("?"):
                gesture = "asking"
            else:
                gesture = EMOTION_GESTURE.get(emotion, "explaining")
                gesture = "explaining" if gesture == "idle" else gesture
        else:
            gesture = "thinking" if emotion in ("Thinking", "Doubtful") and index < count / 2 \
                else "listening"
        plan.append((item["start"], gesture, item["speaker"] == "SHARO"))
    return plan


def gesture_at(plan, t):
    """(previous gesture, current gesture, seconds since the switch, SHARO speaking)."""
    current = max((i for i, entry in enumerate(plan) if entry[0] <= t), default=0)
    start, name, talking = plan[current]
    prev = plan[current - 1][1] if current else name
    return prev, name, t - start, talking


# ---------- drawing the figure ----------

@lru_cache(maxsize=1)
def body_image():
    image = Image.open(os.path.join(HERE, "parts", "body.png")).convert("RGBA")
    return image.resize((round(image.width * SCALE), round(image.height * SCALE)), Image.LANCZOS)


FACE_CENTRE, FACE_TILT = (332, 218), 14      # same numbers make_faces.py used
MOUTH_AT = (FACE_CENTRE[0], FACE_CENTRE[1] + 62)
MOUTH_SHAPES = {1: (30, 14), 2: (34, 28), 3: (36, 44)}   # half width, height by openness level
VISOR_COLOR, MOUTH_COLOR = (6, 5, 22, 255), (70, 215, 255, 255)


def talking_mouth(size, level):
    """Layer that covers the drawn mouth with visor colour and draws an open mouth over it."""
    cover = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(cover).ellipse([MOUTH_AT[0] - 54, MOUTH_AT[1] - 34, MOUTH_AT[0] + 54,
                                   MOUTH_AT[1] + 52], fill=VISOR_COLOR)
    cover = cover.filter(ImageFilter.GaussianBlur(3))
    mouth = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(mouth)
    half, height = MOUTH_SHAPES[level]
    x, y = MOUTH_AT[0], MOUTH_AT[1] + 4
    d.ellipse([x - half, y - height // 2, x + half, y + height // 2], fill=MOUTH_COLOR)
    if level == 3:      # wide open: show the dark inside
        d.ellipse([x - half + 9, y - height // 2 + 8, x + half - 9, y + height // 2 - 5],
                  fill=VISOR_COLOR)
    both = Image.alpha_composite(cover, mouth)
    return both.rotate(FACE_TILT, center=FACE_CENTRE, resample=Image.BICUBIC)


@lru_cache(maxsize=128)
def head_image(emotion, level=0):
    """The head for one emotion. level 0 keeps the emotion's own mouth, 1-3 is an open
    talking mouth (small, medium, wide) for lip sync."""
    path = os.path.join(HERE, "faces", f"{emotion}.png")
    if not os.path.exists(path):
        path = os.path.join(HERE, "faces", "Happy.png")
    full = Image.open(path).convert("RGBA")
    if level:
        full.alpha_composite(talking_mouth(full.size, level))
    head = full.crop((0, 0, 620, 425))
    fade = Image.linear_gradient("L").resize((head.width, 40)).transpose(Image.FLIP_TOP_BOTTOM)
    mask = Image.new("L", head.size, 255)
    mask.paste(fade, (0, head.height - 40))
    head.putalpha(ImageChops.multiply(head.getchannel("A"), mask))
    return head.resize((round(head.width * SCALE), round(head.height * SCALE)), Image.LANCZOS)


def canvas_size():
    body = body_image()
    return body.width + 2 * MARGIN, body.height + 2 * MARGIN


def to_canvas(point):
    return MARGIN + point[0] * SCALE, MARGIN + point[1] * SCALE


ARM_TOP, ARM_HEIGHT = 200, 640     # band of the canvas the arms can reach


def draw_arm(layer, side, target, ss):
    shoulder = SHOULDER[side]
    elbow, hand = ik(shoulder, target, side)
    pts = [((to_canvas(p)[0]) * ss, (to_canvas(p)[1] - ARM_TOP) * ss) for p in (shoulder, elbow, hand)]
    d = ImageDraw.Draw(layer)
    sign = 1 if side == "R" else -1
    width = 58 * SCALE * ss
    d.line(pts, fill=OUT, width=int(width + 14 * ss), joint="curve")
    d.line(pts, fill=FILL, width=int(width), joint="curve")
    d.line([(x - sign * 12 * ss, y) for x, y in pts], fill=LIGHT, width=int(12 * ss), joint="curve")
    d.line([(x + sign * 22 * ss * SCALE * 1.4, y) for x, y in pts], fill=NEON[side],
           width=max(2, int(5 * ss)), joint="curve")
    for (x, y), r in ((pts[0], 34), (pts[1], 30), (pts[2], 40)):
        r *= SCALE * ss
        d.ellipse([x - r - 4 * ss, y - r - 4 * ss, x + r + 4 * ss, y + r + 4 * ss], fill=OUT)
        d.ellipse([x - r, y - r, x + r, y + r], fill=FILL)
    x, y = pts[2]
    r = 12 * SCALE * ss
    d.ellipse([x - 2 * r, y - 2 * r, x - 0.2 * r, y - 0.4 * r], fill=LIGHT)


def figure(emotion, params, talking, t, level=0):
    """RGBA picture of SHARO for one moment, plus where the feet are on it."""
    size = canvas_size()
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    canvas.alpha_composite(body_image(), (MARGIN, MARGIN))

    head = head_image(emotion, level)
    bob = 3 * math.sin(t * 14) if talking else 0
    pad = 70
    layer = Image.new("RGBA", (head.width + 2 * pad, head.height + 2 * pad), (0, 0, 0, 0))
    layer.alpha_composite(head, (pad, pad + int(bob)))
    pivot = (pad + NECK[0] * SCALE, pad + NECK[1] * SCALE)
    layer = layer.rotate(params["head"], center=pivot, resample=Image.BILINEAR)
    canvas.alpha_composite(layer, (MARGIN - pad, MARGIN - pad))

    ss = 2
    arms = Image.new("RGBA", (size[0] * ss, ARM_HEIGHT * ss), (0, 0, 0, 0))
    draw_arm(arms, "L", (params["lx"], params["ly"]), ss)
    draw_arm(arms, "R", (params["rx"], params["ry"]), ss)
    canvas.alpha_composite(arms.reduce(ss), (0, ARM_TOP))

    feet = (MARGIN + FEET[0] * SCALE, MARGIN + FEET[1] * SCALE)
    if abs(params["tilt"]) > 0.2:
        canvas = canvas.rotate(params["tilt"], center=feet, resample=Image.BILINEAR)
    return canvas, feet


@lru_cache(maxsize=1)
def halo():
    """Soft blue glow behind SHARO, made once from the resting pose."""
    canvas, feet = figure("Happy", gesture_params("idle", 0), False, 0)
    mask = canvas.getchannel("A").filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(26))
    glow = Image.new("RGBA", canvas.size, (90, 150, 255, 0))
    glow.putalpha(mask.point(lambda v: int(v * 0.55)))
    return glow


def draw_ground(im):
    """Holographic floor ring and soft shadow under the feet."""
    layer = Image.new("RGBA", (620, 200), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([40, 60, 580, 150], fill=(0, 0, 0, 120))
    d.ellipse([60, 70, 560, 140], outline=(70, 160, 255, 230), width=5)
    d.ellipse([110, 85, 510, 128], outline=(170, 100, 255, 200), width=3)
    layer = layer.filter(ImageFilter.GaussianBlur(1.5))
    im.paste(layer, (STAND[0] - 310, STAND[1] - 112), layer)


def place_figure(im, emotion, params, talking, t, level=0):
    canvas, feet = figure(emotion, params, talking, t, level)
    x, y = round(STAND[0] - feet[0]), round(STAND[1] - feet[1] + params["dy"])
    glow = halo()
    im.paste(glow, (STAND[0] - round(feet[0]), STAND[1] - round(feet[1])), glow)
    im.paste(canvas, (x, y), canvas)


# ---------- dialogue boxes ----------

BOX_W, BOX_BOTTOM, TAIL = 830, 925, 62
LOOK = {"SHARO": dict(x=40, tip=300, fill=(46, 20, 74), edge=(214, 80, 255), name="SHARO"),
        "Lina": dict(x=210, tip=800, fill=(12, 38, 76), edge=(45, 200, 255), name="Lina")}


def layout(text, font_for, wrap):
    for size in (46, 42, 38, 34, 30):
        f = font_for(size)
        rows = wrap(text, f, BOX_W - 90)
        if len(rows) <= 4:
            break
    return size, tuple(rows)


@lru_cache(maxsize=64)
def box_image(who, rows, size, font_for):
    style = LOOK[who]
    f = font_for(size)
    step = int(size * 1.28)
    height = 100 + step * len(rows)
    pad = 34
    img = Image.new("RGBA", (BOX_W + 2 * pad, height + TAIL + 2 * pad), (0, 0, 0, 0))
    tip = style["tip"] - style["x"]
    d = ImageDraw.Draw(img)
    shape = [pad, pad, pad + BOX_W, pad + height]
    tail = [(pad + tip - 30, pad + height - 6), (pad + tip + 30, pad + height - 6),
            (pad + tip, pad + height + TAIL)]
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.rounded_rectangle(shape, 46, outline=style["edge"] + (255,), width=12)
    g.polygon(tail, fill=style["edge"] + (255,))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(14)))
    d.rounded_rectangle(shape, 46, fill=style["fill"] + (245,), outline=style["edge"] + (255,), width=6)
    d.polygon(tail, fill=style["fill"] + (245,))
    d.line([tail[0], tail[2], tail[1]], fill=style["edge"] + (255,), width=6)
    d.rectangle([tail[0][0] + 4, tail[0][1] - 4, tail[1][0] - 4, tail[0][1] + 4],
                fill=style["fill"] + (245,))
    d.rounded_rectangle([pad + 30, pad - 4, pad + 60 + f.getlength(style["name"]) * 0.7, pad + 44], 22,
                        fill=style["edge"] + (255,))
    d.text((pad + 42, pad + 2), style["name"], font=font_for(30), fill=(13, 10, 32))
    return img, step, pad, height


def line_state(scenes, t):
    """The line whose box is open at time t: (line, open amount 0-1) or None."""
    for scene in scenes:
        for item in scene["lines"]:
            if item["start"] - 0.05 <= t <= item["end"] + 0.3:
                opening = smooth((t - item["start"] + 0.05) / 0.25)
                closing = 1 - smooth((t - item["end"]) / 0.25)
                return item, min(opening, closing)
    return None


def draw_dialogue(im, item, amount, t, font_for, wrap, clean):
    if amount <= 0.01:
        return
    who = item["speaker"] if item["speaker"] in LOOK else "Lina"
    text = clean(item["text"])
    size, rows = layout(text, font_for, wrap)
    img, step, pad, height = box_image(who, rows, size, font_for)
    style = LOOK[who]
    tipx, tipy = style["tip"], BOX_BOTTOM + TAIL
    scale = 0.55 + 0.45 * amount
    if amount < 0.999:
        small = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))))
        small.putalpha(small.getchannel("A").point(lambda v: int(v * amount)))
        im.paste(small, (round(tipx - (pad + style["tip"] - style["x"]) * scale),
                         round(tipy + pad * scale - small.height)), small)
        return
    left, top = style["x"] - pad, tipy + pad - img.height
    im.paste(img, (left, top), img)
    words = text.split()
    span = max(0.3, (item["end"] - item["start"]) * 0.85)
    shown = len(words) if t >= item["end"] else max(1, math.ceil(len(words) * (t - item["start"]) / span))
    d = ImageDraw.Draw(im)
    f, count = font_for(size), 0
    for row_number, row in enumerate(rows):
        row_words = row.split()
        visible = row_words[:max(0, shown - count)]
        count += len(row_words)
        if visible:
            d.text((style["x"] + 45, top + pad + 64 + step * row_number), " ".join(visible),
                   font=f, fill=(255, 255, 255))


# ---------- background ----------

def tech_background(base):
    """Dark navy / violet base with circuit traces, node graphs and a hologram grid."""
    im = base.copy()
    rnd = random.Random(7)
    d = ImageDraw.Draw(im)
    trace, node = (34, 48, 104), (70, 110, 220)
    for _ in range(26):
        x, y = rnd.randrange(0, W, 30), rnd.randrange(0, H, 30)
        pts = [(x, y)]
        for _ in range(rnd.randint(2, 4)):
            if rnd.random() < 0.5:
                x += rnd.choice((-1, 1)) * rnd.randrange(60, 240, 30)
            else:
                y += rnd.choice((-1, 1)) * rnd.randrange(60, 240, 30)
            pts.append((x, y))
        d.line(pts, fill=trace, width=3, joint="curve")
        d.ellipse([pts[-1][0] - 8, pts[-1][1] - 8, pts[-1][0] + 8, pts[-1][1] + 8], outline=node, width=3)
    # small connected-node graphs in the corners
    for cx, cy in ((900, 330), (140, 1010)):
        nodes = [(cx + rnd.randint(-90, 90), cy + rnd.randint(-70, 70)) for _ in range(6)]
        for a in nodes:
            for b in nodes:
                if a < b and math.dist(a, b) < 150:
                    d.line([a, b], fill=(52, 80, 170), width=2)
        for a in nodes:
            d.ellipse([a[0] - 7, a[1] - 7, a[0] + 7, a[1] + 7], fill=(90, 120, 255))
    # holographic arcs
    for i in range(3):
        d.arc([-300 - i * 60, 700 - i * 60, 700 + i * 60, 1700 + i * 60], 280, 350,
              fill=(60, 50, 140), width=3)
    return im.filter(ImageFilter.GaussianBlur(0.6))


SYMBOLS = ["{ }", "01", "AI", "Σ", "</>", "→", "∂", "ML"]


def draw_floating(im, t, font_for):
    d = ImageDraw.Draw(im)
    rnd = random.Random(3)
    for i, symbol in enumerate(SYMBOLS):
        x = rnd.randrange(60, W - 100) + 14 * math.sin(t * 0.7 + i)
        y = (rnd.randrange(0, H) - t * (14 + i * 3)) % H
        d.text((x, y), symbol, font=font_for(34 + (i % 3) * 8), fill=(60 + i * 6, 74, 150))
