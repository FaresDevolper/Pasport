"""أنيميشن الختم المعدني بصيغة MP4 مع صوت."""
import math
import random
import shutil
import struct
import subprocess
import tempfile
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from renderer import draw_stamps, layout

SIZE, SCALE, FPS, RATE = (840, 560), 0.7, 30, 44100


def ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return shutil.which("ffmpeg") or "ffmpeg"


def metal_seal() -> Image.Image:
    """ختم معدني بمقبض، قاعدته عند أسفل الصورة."""
    seal = Image.new("RGBA", (280, 340))

    def cylinder(box, radius):
        x0, y0, x1, y1 = box
        grad = Image.new("RGB", (x1 - x0, y1 - y0))
        d = ImageDraw.Draw(grad)
        for x in range(grad.width):
            t = x / grad.width
            v = int(55 + 150 * math.sin(math.pi * t) ** 2 + 50 * math.exp(-((t - .3) / .06) ** 2))
            d.line((x, 0, x, grad.height), fill=(v - 8, v, min(v + 10, 255)))
        mask = Image.new("L", grad.size)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, grad.width - 1, grad.height - 1), radius, fill=255)
        seal.paste(grad, (x0, y0), mask)

    cylinder((80, 0, 200, 110), 55)     # المقبض
    cylinder((112, 95, 168, 210), 8)    # العنق
    cylinder((55, 195, 225, 250), 20)
    cylinder((12, 240, 268, 325), 22)   # القاعدة
    ImageDraw.Draw(seal).rounded_rectangle((20, 318, 260, 339), 8, fill=(38, 42, 50, 255))
    return seal


def sound(path: Path, hits: list[float], length: float):
    """ضربة ختم: دقة عميقة + طقة + رنين معدني."""
    buf = [0.0] * int(RATE * length)
    rng = random.Random(7)
    for hit in hits:
        start = int(hit * RATE)
        for i in range(int(RATE * .7)):
            if start + i >= len(buf):
                break
            t = i / RATE
            thud = math.sin(2 * math.pi * (55 * t + 2.2 * (1 - math.exp(-30 * t)))) * math.exp(-9 * t)
            snap = rng.uniform(-1, 1) * math.exp(-90 * t)
            ring = sum(math.sin(2 * math.pi * f * t) for f in (820, 1370, 2210)) / 3 * math.exp(-11 * t)
            buf[start + i] += thud * .95 + snap * .55 + ring * .18
    with wave.open(str(path), "wb") as w:
        w.setparams((1, 2, RATE, 0, "NONE", "NONE"))
        w.writeframes(b"".join(struct.pack("<h", int(math.tanh(v * 1.4) * 31000)) for v in buf))


def build_video(card: Image.Image, marks: list, new: list[int]) -> bytes:
    places = layout(marks)
    seal = metal_seal()
    seal = seal.resize((int(seal.width * SCALE), int(seal.height * SCALE)), Image.Resampling.LANCZOS)
    done = [i for i in range(len(marks)) if i not in new]

    def small(img):
        return img.resize(SIZE, Image.Resampling.LANCZOS).convert("RGBA")

    def frame(base, i, height, shake=0):
        cx, cy = int(places[i][0] * SCALE), int(places[i][1] * SCALE)
        img = base.copy()
        k = max(0.0, 1 - height / 360)
        spread = int(105 + 50 * (1 - k))
        pad = 60
        shadow = Image.new("RGBA", (2 * (spread + pad), 2 * (42 + pad)))
        ImageDraw.Draw(shadow).ellipse((pad, pad, pad + 2 * spread, pad + 84), fill=(0, 0, 0, int(190 * k)))
        shadow = shadow.filter(ImageFilter.GaussianBlur(8 + 16 * (1 - k)))
        layer = Image.new("RGBA", SIZE)
        layer.paste(shadow, (cx - shadow.width // 2, cy + 10 - shadow.height // 2))
        img.alpha_composite(layer)
        layer = Image.new("RGBA", SIZE)
        layer.paste(seal, (cx - seal.width // 2, int(cy + 24 - seal.height - height)))
        img.alpha_composite(layer)
        if shake:
            moved = Image.new("RGBA", SIZE, (11, 12, 16, 255))
            moved.paste(img, (shake, -shake // 2))
            img = moved
        return img.convert("RGB").tobytes()

    current = small(draw_stamps(card, marks, done))
    frames = [current.convert("RGB").tobytes()] * 6
    hits = []
    for i in new:
        done = done + [i]
        stamped = small(draw_stamps(card, marks, done))
        frames += [frame(current, i, 420 * (1 - (n / 13) ** 3)) for n in range(13)]
        hits.append(len(frames) / FPS)
        frames += [frame(stamped, i, 0, s) for s in (9, -7, 5, -3, 2, 0)]
        frames += [frame(stamped, i, 0)] * 6
        frames += [frame(stamped, i, 480 * (n / 10) ** 2) for n in range(1, 11)]
        current = stamped
    frames += [current.convert("RGB").tobytes()] * 36

    with tempfile.TemporaryDirectory() as tmp:
        audio, out = Path(tmp) / "a.wav", Path(tmp) / "v.mp4"
        sound(audio, hits, len(frames) / FPS)
        subprocess.run(
            [ffmpeg(), "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "840x560",
             "-r", str(FPS), "-i", "-", "-i", str(audio), "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "21", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
             "-movflags", "+faststart", str(out)],
            input=b"".join(frames), check=True, timeout=60)
        return out.read_bytes()
