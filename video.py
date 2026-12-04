"""Turns a storyboard into a 9:16 reel (with voice clips)."""
import io
import math
import os
import random
import shutil
import subprocess
import tempfile
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import puppet

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS, RATE = 1080, 1920, 15, 44100
PINK, BLUE, WHITE = (214, 80, 255), (45, 200, 255), (255, 255, 255)
DARK, SOFT_PINK, SOFT_BLUE = (13, 10, 32), (46, 20, 74), (12, 38, 76)

WORDS_PER_SEC, BREATH, GAP, MEME_GAP = 1.8, 0.8, 1.0, 2.0


@lru_cache(maxsize=None)
def font(size):
    return ImageFont.truetype(os.path.join(HERE, "fonts", "ComicRelief-Bold.ttf"), size)


def clean(text):
    """Drop emojis and symbols the font cannot draw."""
    kept = "".join(c for c in str(text) if ord(c) < 0x2190 or c in "→≠≈≤≥")
    return " ".join(kept.split())


def wrap(text, f, width):
    rows = [""]
    for word in text.split():
        test = f"{rows[-1]} {word}".strip()
        if f.getlength(test) <= width or not rows[-1]:
            rows[-1] = test
        else:
            rows.append(word)
    return rows


def fit(text, width, max_rows, size):
    """Largest font (up to `size`) at which the text fits the box."""
    while True:
        rows = wrap(text, font(size), width)
        fits = len(rows) <= max_rows and all(font(size).getlength(r) <= width for r in rows)
        if fits or size <= 26:
            return font(size), rows
        size -= 4


# ---------- doodles (drawn in the box x 560-1030, y 1050-1500) ----------

def line(d, pts, color=WHITE, width=10):
    rnd = random.Random(len(pts) + int(pts[0][1]))
    out = []
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        steps = max(2, int(math.dist((x1, y1), (x2, y2)) // 35))
        for i in range(steps):
            t = i / steps
            out.append((x1 + (x2 - x1) * t + rnd.uniform(-2.5, 2.5),
                        y1 + (y2 - y1) * t + rnd.uniform(-2.5, 2.5)))
    out.append(pts[-1])
    d.line(out, fill=color, width=width, joint="curve")


def label(d, xy, text, size=50, color=BLUE):
    d.text(xy, text, font=font(size), fill=color, anchor="mm")


def box(d, xy, color=BLUE, fill=SOFT_BLUE, radius=30):
    d.rounded_rectangle(xy, radius, fill=fill, outline=color, width=10)


def heart(d, x, y, s):
    d.ellipse([x - s, y - s, x, y], fill=PINK)
    d.ellipse([x, y - s, x + s, y], fill=PINK)
    d.polygon([(x - s, y - s / 2), (x + s, y - s / 2), (x, y + s)], fill=PINK)


def question(d):
    label(d, (740, 1250), "?", 280, PINK)
    label(d, (930, 1180), "?", 170)


def exam(d):
    box(d, [640, 1070, 970, 1460])
    label(d, (805, 1130), "EXAM", 55)
    for y in (1200, 1250, 1300):
        line(d, [(685, y), (925, y)], width=6)
    d.ellipse([755, 1330, 855, 1440], outline=PINK, width=14)


def book(d):
    for x1, x2 in ((590, 800), (800, 1010)):
        box(d, [x1, 1130, x2, 1420], PINK, SOFT_PINK, 18)
        for y in (1200, 1255, 1310, 1365):
            line(d, [(x1 + 35, y), (x2 - 35, y)], width=6)


def brain(d):
    for x, y, r in ((720, 1210, 100), (860, 1200, 110), (730, 1320, 90), (870, 1320, 100)):
        d.ellipse([x - r, y - r, x + r, y + r], fill=SOFT_PINK, outline=PINK, width=8)
    line(d, [(800, 1130), (780, 1220), (820, 1290), (790, 1400)], BLUE)


def chart(d):
    line(d, [(620, 1100), (620, 1430), (1000, 1430)], BLUE, 12)
    line(d, [(640, 1390), (720, 1290), (800, 1330), (880, 1200), (985, 1120)], PINK, 14)


def laptop(d):
    box(d, [650, 1130, 960, 1350])
    d.polygon([(600, 1420), (1010, 1420), (960, 1350), (650, 1350)], fill=SOFT_PINK, outline=PINK)
    label(d, (805, 1240), "</>", 90, PINK)


def phone(d):
    box(d, [700, 1060, 910, 1470], PINK, SOFT_PINK, 40)
    for y, x in ((1140, 730), (1230, 780), (1320, 730)):
        d.rounded_rectangle([x, y, x + 100, y + 55], 25, fill=BLUE)


def food(d):
    d.ellipse([610, 1180, 1000, 1390], fill=SOFT_BLUE, outline=BLUE, width=10)
    for i, colour in enumerate([PINK, BLUE, (255, 190, 40), (60, 190, 110)]):
        x = 690 + i * 75
        d.ellipse([x - 45, 1240, x + 45, 1330], fill=colour, outline=WHITE, width=5)


def dress(d):
    pts = [(720, 1110), (790, 1110), (800, 1160), (810, 1110), (880, 1110),
           (850, 1240), (950, 1440), (650, 1440), (750, 1240), (720, 1110)]
    d.polygon(pts, fill=SOFT_PINK)
    line(d, pts, PINK)
    line(d, [(750, 1240), (850, 1240)], BLUE)


def bowler(d):
    """Stick-figure bowler throwing a ball."""
    d.ellipse([680, 1090, 760, 1170], outline=PINK, width=10)
    line(d, [(720, 1170), (720, 1320)], PINK, 12)
    line(d, [(720, 1320), (670, 1440)], PINK, 12)
    line(d, [(720, 1320), (790, 1440)], PINK, 12)
    line(d, [(720, 1200), (800, 1130), (840, 1100)], PINK, 12)
    line(d, [(720, 1210), (660, 1270)], PINK, 12)
    d.ellipse([850, 1070, 910, 1130], fill=(220, 40, 70), outline=WHITE, width=5)
    for x in (900, 940, 980):
        line(d, [(x, 1300), (x, 1440)], BLUE, 10)
    line(d, [(895, 1290), (985, 1290)], BLUE, 8)


def stumps(d):
    for x in (740, 810, 880):
        line(d, [(x, 1200), (x, 1440)], BLUE, 14)
    line(d, [(725, 1190), (820, 1180)], PINK, 10)
    line(d, [(805, 1180), (895, 1190)], PINK, 10)
    d.ellipse([930, 1280, 990, 1340], fill=(220, 40, 70), outline=WHITE, width=5)
    label(d, (760, 1110), "OUT!", 70, PINK)


def bulb(d):
    d.ellipse([690, 1100, 910, 1320], fill=(255, 205, 60), outline=WHITE, width=8)
    box(d, [750, 1310, 850, 1420], radius=15)
    for a, b in (((610, 1120), (665, 1150)), ((990, 1120), (935, 1150)), ((800, 1040), (800, 1075))):
        line(d, [a, b], PINK, 14)


def check(d):
    d.ellipse([640, 1110, 970, 1440], fill=SOFT_BLUE, outline=BLUE, width=10)
    line(d, [(710, 1280), (785, 1360), (910, 1200)], PINK, 28)


def cross(d):
    d.ellipse([640, 1110, 970, 1440], fill=SOFT_PINK, outline=PINK, width=10)
    line(d, [(720, 1190), (890, 1360)], WHITE, 28)
    line(d, [(890, 1190), (720, 1360)], WHITE, 28)


def data(d):
    for y in (1330, 1240, 1150):
        d.ellipse([660, y + 40, 950, y + 120], fill=SOFT_BLUE, outline=BLUE, width=8)
        d.rectangle([660, y, 950, y + 80], fill=SOFT_BLUE)
        line(d, [(660, y), (660, y + 80)], BLUE)
        line(d, [(950, y), (950, y + 80)], BLUE)
        d.ellipse([660, y - 40, 950, y + 40], fill=SOFT_PINK, outline=PINK, width=8)


def search(d):
    d.ellipse([640, 1110, 880, 1350], fill=SOFT_BLUE, outline=BLUE, width=18)
    line(d, [(850, 1320), (975, 1445)], PINK, 34)


def love(d):
    for x, y, s in ((700, 1180, 70), (900, 1280, 95), (720, 1380, 50)):
        heart(d, x, y, s)


def cta(d):
    for i, word in enumerate(["FOLLOW", "COMMENT", "SHARE"]):
        y = 1180 + i * 110
        d.rounded_rectangle([650, y - 42, 960, y + 42], 40, fill=BLUE if i == 1 else PINK)
        label(d, (805, y), word, 46, DARK)


DOODLES = {f.__name__: f for f in (question, exam, book, brain, chart, laptop, phone, food,
                                   dress, bowler, stumps, bulb, check, cross, data, search,
                                   love, cta)}


# ---------- shared drawing ----------

@lru_cache(maxsize=None)
def background():
    base = Image.new("RGB", (W, H), DARK)
    glow = base.copy()
    g = ImageDraw.Draw(glow)
    g.ellipse([-350, -250, 650, 650], fill=(52, 18, 92))
    g.ellipse([500, 1300, 1450, 2150], fill=(10, 48, 96))
    base = Image.blend(base, glow.filter(ImageFilter.GaussianBlur(160)), 0.9)
    d = ImageDraw.Draw(base)
    for x in range(0, W + 1, 90):
        d.line([(x, 0), (x, H)], fill=(30, 26, 62), width=2)
    for y in range(0, H, 90):
        d.line([(0, y), (W, y)], fill=(30, 26, 62), width=2)
    return base


@lru_cache(maxsize=64)
def headline_layer(text):
    f, rows = fit(clean(text), 960, 2, 86)
    style = dict(font=f, anchor="mm", align="center", spacing=14)
    layer = Image.new("RGBA", (W, 480), PINK + (0,))
    ImageDraw.Draw(layer).multiline_text((W / 2, 320), "\n".join(rows), fill=PINK + (255,),
                                         stroke_width=12, stroke_fill=PINK + (255,), **style)
    layer = layer.filter(ImageFilter.GaussianBlur(18))
    ImageDraw.Draw(layer).multiline_text((W / 2, 320), "\n".join(rows), fill=WHITE,
                                         stroke_width=4, stroke_fill=(120, 40, 190), **style)
    return layer


@lru_cache(maxsize=20)
def mascot(name):
    image = Image.open(os.path.join(HERE, name)).convert("RGBA")
    image.thumbnail((500, 540), Image.LANCZOS)
    pad = 60
    size = (image.width + 2 * pad, image.height + 2 * pad)
    mask = Image.new("L", size, 0)
    mask.paste(image.getchannel("A"), (pad, pad))
    mask = mask.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.GaussianBlur(22))
    out = Image.new("RGBA", size, (90, 170, 255, 0))
    out.putalpha(mask.point(lambda v: int(v * 0.85)))
    out.alpha_composite(image, (pad, pad))
    return out


def badge(d, episode, y):
    text = f"SHARO Doubt #{episode}"
    half = font(42).getlength(text) / 2 + 36
    d.rounded_rectangle([W / 2 - half, y - 36, W / 2 + half, y + 36], 36,
                        fill=SOFT_BLUE, outline=BLUE, width=4)
    label(d, (W / 2, y), text, 42, WHITE)


def bubbles(d, said):
    """Latest two lines; shrinks the text until they fit above the doodles."""
    said = said[-2:]
    for size in (44, 40, 36, 32, 28):
        f, step = font(size), size + 10
        blocks = [(who, wrap(clean(text), f, 750)) for who, text in said]
        if sum(108 + step * len(rows) for _, rows in blocks) <= 540:
            break
    y = 480
    for who, rows in blocks:
        height = 88 + step * len(rows)
        left = who == "SHARO"
        x, colour = (60, PINK) if left else (180, BLUE)
        d.rounded_rectangle([x, y, x + 840, y + height], 48,
                            fill=SOFT_PINK if left else SOFT_BLUE, outline=colour, width=7)
        d.text((x + 45, y + 16), who, font=font(34), fill=colour)
        for i, row in enumerate(rows):
            d.text((x + 45, y + 62 + step * i), row, font=f, fill=WHITE)
        y += height + 20


def pose(story, scene_number, scenes=None):
    """First half of the scenes uses the start emotion, second half the end emotion."""
    scenes = scenes or len(story["scenes"])
    emotion = story["emotion_start"] if scene_number < scenes / 2 else story["emotion_end"]
    name = os.path.join("faces", f"{emotion}.png")
    return name if os.path.exists(os.path.join(HERE, name)) else "sharo.png"


# ---------- timing and audio ----------

def estimate(text):
    words = sum(any(c.isalnum() for c in w) for w in text.split())
    return round(words / WORDS_PER_SEC + BREATH, 2)


def timeline(story, clip_seconds=None):
    """Start and end of every scene and line. Recorded clips set the real length."""
    clip_seconds = clip_seconds or {}
    scenes, clock, number = [], 0.0, 0
    for scene in story["scenes"]:
        start, lines = clock, []
        for item in scene["lines"]:
            spoken = clip_seconds.get(number, estimate(item["text"]))
            lines.append(dict(item, number=number, start=clock, end=clock + spoken))
            clock += spoken + GAP
            number += 1
        gap_start = None
        if scene.get("meme_gap"):
            gap_start = clock - GAP
            clock += MEME_GAP - GAP
        scenes.append(dict(scene, start=start, end=clock, lines=lines, gap_start=gap_start))
    return scenes


def ffmpeg_path():
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg  # bundled binary, so Windows needs no separate install

    return imageio_ffmpeg.get_ffmpeg_exe()


def decode(audio_bytes, folder):
    """Any recording to mono 16-bit PCM."""
    source = os.path.join(folder, "clip")
    with open(source, "wb") as file:
        file.write(audio_bytes)
    done = subprocess.run([ffmpeg_path(), "-loglevel", "error", "-i", source, "-f", "s16le",
                           "-ac", "1", "-ar", str(RATE), "pipe:1"], capture_output=True)
    if done.returncode or not done.stdout:
        raise RuntimeError("Recording-a padikka mudiyala. Andha line-a thirumba record pannu.")
    return done.stdout


def pitch_shift(pcm, folder, factor):
    """Raise (or lower) the pitch without changing the length much."""
    if factor == 1.0:
        return pcm
    source = os.path.join(folder, "pitch.pcm")
    with open(source, "wb") as file:
        file.write(pcm)
    done = subprocess.run(
        [ffmpeg_path(), "-loglevel", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1",
         "-i", source, "-af", f"asetrate={int(RATE * factor)},aresample={RATE},atempo={1 / factor:.4f}",
         "-f", "s16le", "-ac", "1", "-ar", str(RATE), "pipe:1"], capture_output=True)
    return done.stdout if done.returncode == 0 and done.stdout else pcm


def small_wav(audio_bytes, folder):
    """Any recording to a small 16 kHz mono WAV, for sending to Gemini."""
    source = os.path.join(folder, "voice_in")
    with open(source, "wb") as file:
        file.write(audio_bytes)
    done = subprocess.run([ffmpeg_path(), "-loglevel", "error", "-i", source, "-ac", "1",
                           "-ar", "16000", "-f", "wav", "pipe:1"], capture_output=True)
    return done.stdout if done.returncode == 0 and done.stdout else audio_bytes


SILENCE = ("silenceremove=start_periods=1:start_threshold=-36dB:start_silence=0.12:"
           "detection=rms")      # trims the start; run on the reversed clip for the end


def _ffmpeg_wav(source, chain):
    out = source + ".wav"           # a real file, so the WAV header has the right length
    done = subprocess.run(
        [ffmpeg_path(), "-nostdin", "-y", "-loglevel", "error", "-i", source, "-af", chain,
         "-ac", "1", "-ar", str(RATE), out], capture_output=True, timeout=120)
    if done.returncode or not os.path.exists(out):
        return None
    with open(out, "rb") as file:
        data = file.read()
    return data if len(data) > 2000 else None


def clean_voice(audio_bytes, denoise=True):
    """Recording to a clean 44.1 kHz mono WAV: low rumble and background noise reduced,
    silence at the start and end trimmed, loudness set to a common level (-16 LUFS).
    Two ffmpeg passes (one pass with all filters can hang in some ffmpeg builds).
    Falls back to the original recording if ffmpeg cannot do it."""
    steps = ["highpass=f=80"]
    if denoise:
        steps.append("afftdn=nr=20:nf=-35:tn=1")
    steps += [SILENCE, "areverse", SILENCE, "areverse"]
    try:
        with tempfile.TemporaryDirectory() as folder:
            first, second = os.path.join(folder, "a"), os.path.join(folder, "b")
            with open(first, "wb") as file:
                file.write(audio_bytes)
            trimmed = _ffmpeg_wav(first, ",".join(steps))
            if trimmed is None:
                return audio_bytes
            with open(second, "wb") as file:
                file.write(trimmed)
            return _ffmpeg_wav(second, "loudnorm=I=-16:TP=-1.5:LRA=11") or trimmed
    except (subprocess.TimeoutExpired, OSError):
        return audio_bytes


# ---------- outputs ----------

def frame(t, scene, number, episode, face="sharo.png"):
    im = background().copy()
    title = headline_layer(scene["headline"])
    im.paste(title, (0, 0), title)
    d = ImageDraw.Draw(im)
    badge(d, episode, 130)
    said = [(l["speaker"], l["text"]) for l in scene["lines"] if t >= l["start"]]
    if said:
        bubbles(d, said)
    DOODLES.get(scene.get("doodle"), question)(d)
    sprite = mascot(face)
    bob = int(10 * math.sin(t * 4))
    im.paste(sprite, (70 + (470 - sprite.width) // 2, 1605 - sprite.height + bob), sprite)
    return im


@lru_cache(maxsize=1)
def stage():
    return puppet.tech_background(background())


def emotion_of(story, index, count):
    return story["emotion_start"] if index < count / 2 else story["emotion_end"]


def reel_frame(t, scenes, index, episode, story, plan, level=0):
    """One frame of the animated reel: puppet SHARO, one dialogue box, doodles, tech background."""
    scene = scenes[index]
    im = stage().copy()
    puppet.draw_floating(im, t, font)
    title = headline_layer(scene["headline"])
    im.paste(title, (0, 0), title)
    badge(ImageDraw.Draw(im), episode, 130)

    doodle = DOODLES.get(scene.get("doodle"), question)
    since = t - scene["start"]
    if since >= 0.45:
        doodle(ImageDraw.Draw(im))
    else:  # fade the doodle in
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        doodle(ImageDraw.Draw(layer))
        layer.putalpha(layer.getchannel("A").point(lambda v: int(v * max(0.0, since) / 0.45)))
        im.paste(layer, (0, 0), layer)

    prev, name, elapsed, talking = puppet.gesture_at(plan, t)
    params = puppet.blended(prev, name, elapsed, t)
    puppet.draw_ground(im)
    puppet.place_figure(im, emotion_of(story, index, len(scenes)), params, talking, t, level)

    state = puppet.line_state(scenes, t)
    if state:
        puppet.draw_dialogue(im, state[0], state[1], t, font, wrap, clean)
    return im


def envelope_levels(pcm, fps):
    """Mouth level 0-3 for every video frame of one spoken clip, from how loud it is."""
    import array

    samples = array.array("h")
    samples.frombytes(pcm[:len(pcm) // 2 * 2])
    step = max(1, RATE // fps)
    loud = []
    for start in range(0, len(samples), step):
        part = samples[start:start + step]
        loud.append((sum(s * s for s in part) / len(part)) ** 0.5 if part else 0.0)
    peak = sorted(loud)[int(len(loud) * 0.95)] if loud else 0
    if peak <= 0:
        return [0] * len(loud)
    out = []
    for i in range(len(loud)):
        near = loud[max(0, i - 1):i + 2]
        ratio = sum(near) / len(near) / peak
        out.append(3 if ratio > 0.65 else 2 if ratio > 0.35 else 1 if ratio > 0.12 else 0)
    return out


def guess_level(text, since):
    """No audio yet (draft): flap the mouth at a speaking rhythm so the draft still looks alive."""
    beat = abs(math.sin(math.pi * 4.2 * since + (len(text) % 7)))
    return 3 if beat > 0.8 else 2 if beat > 0.5 else 1 if beat > 0.2 else 0


def mouth_level(scenes, levels, fps, t):
    """Mouth level at time t: only the line SHARO is saying moves the mouth."""
    for scene in scenes:
        for item in scene["lines"]:
            if item["speaker"] == "SHARO" and item["start"] <= t < item["end"]:
                line = levels.get(item["number"])
                if line is None:
                    return guess_level(item["text"], t - item["start"])
                return line[min(int((t - item["start"]) * fps), len(line) - 1)] if line else 0
    return 0


def render_video(story, episode, clips=None, progress=None, fps=FPS, draft=False):
    """Return MP4 bytes. `clips` maps line number to recorded audio bytes."""
    with tempfile.TemporaryDirectory() as folder:
        pcm = {n: decode(data, folder) for n, data in (clips or {}).items()}
        scenes = timeline(story, {n: len(p) / 2 / RATE for n, p in pcm.items()})
        total = round(scenes[-1]["end"] * fps)
        plan = puppet.schedule(story, scenes)
        levels = {n: envelope_levels(sound, fps) for n, sound in pcm.items()}

        track = bytearray(int(total / fps * RATE) * 2)
        for scene in scenes:
            for item in scene["lines"]:
                sound = pcm.get(item["number"])
                if sound:
                    at = int(item["start"] * RATE) * 2
                    sound = sound[:len(track) - at]
                    track[at:at + len(sound)] = sound
        voice = os.path.join(folder, "voice.pcm")
        with open(voice, "wb") as file:
            file.write(track)

        out = os.path.join(folder, "reel.mp4")
        process = subprocess.Popen(
            [ffmpeg_path(), "-y", "-loglevel", "error",
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
             "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", voice,
             *(["-vf", "scale=540:960", "-preset", "ultrafast"] if draft else []),
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac",
             "-shortest", "-movflags", "+faststart", out],
            stdin=subprocess.PIPE)
        index = 0
        for n in range(total):
            t = n / fps
            while index < len(scenes) - 1 and t >= scenes[index]["end"]:
                index += 1
            process.stdin.write(reel_frame(t, scenes, index, episode, story, plan,
                                           mouth_level(scenes, levels, fps, t)).tobytes())
            if progress and n % 30 == 0:
                progress(n / total)
        process.stdin.close()
        if process.wait():
            raise RuntimeError("Video create panna mudiyala (ffmpeg error).")
        with open(out, "rb") as file:
            return file.read()


def export_wide(mp4_bytes):
    """16:9 (1920x1080) version for normal YouTube: the 9:16 reel sits in the middle
    over a blurred copy of itself."""
    with tempfile.TemporaryDirectory() as folder:
        source, out = os.path.join(folder, "in.mp4"), os.path.join(folder, "wide.mp4")
        with open(source, "wb") as file:
            file.write(mp4_bytes)
        graph = ("[0:v]split[a][b];[a]scale=1920:1080:force_original_aspect_ratio=increase,"
                 "crop=1920:1080,boxblur=40:6[bg];[b]scale=-2:1080[fg];"
                 "[bg][fg]overlay=(W-w)/2:0,format=yuv420p")
        done = subprocess.run(
            [ffmpeg_path(), "-y", "-loglevel", "error", "-i", source, "-filter_complex", graph,
             "-c:v", "libx264", "-preset", "veryfast", "-c:a", "copy", "-movflags", "+faststart", out],
            capture_output=True)
        if done.returncode:
            raise RuntimeError("YouTube 16:9 video create panna mudiyala (ffmpeg error).")
        with open(out, "rb") as file:
            return file.read()
