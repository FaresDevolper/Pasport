"""رسم صورة الجواز والختم."""
import io
import math
import random
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from dateutil.relativedelta import relativedelta
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFont, ImageOps, features

ASSETS = Path(__file__).parent / "assets"
W, H = 1200, 800
BLACK = (11, 12, 16)
WHITE = (255, 255, 255)
SNOW = (232, 238, 244)
SKY = (184, 220, 236)
GOLD = (218, 190, 138)  # ختم الأعضاء القدامى 2025
RED = (232, 112, 112)
PINK = (232, 160, 236)  # ختم الداعم
RAQM = features.check("raqm")


@dataclass
class PassportData:
    user_id: int
    username: str
    display_name: str
    joined_at: datetime | None
    tag: str | None
    issued_at: datetime
    avatar: bytes | None = None
    banner: bytes | None = None
    job: str | None = None
    expires_at: datetime | None = None


ARABIC_FONT = next((p for p in (ASSETS / "fonts" / f"arabic.{e}" for e in ("ttf", "otf")) if p.exists()), None)


def has_arabic(text: str) -> bool:
    return any("\u0600" <= c <= "\u06ff" for c in text)


def font(size, name="DejaVuSans", text=""):
    if ARABIC_FONT and has_arabic(text):  # خطك الخاص للنصوص العربية
        return ImageFont.truetype(str(ARABIC_FONT), size,
                                  layout_engine=ImageFont.Layout.RAQM if RAQM else ImageFont.Layout.BASIC)
    return ImageFont.truetype(str(ASSETS / "fonts" / f"{name}.ttf"), size,
                              layout_engine=ImageFont.Layout.RAQM if RAQM else ImageFont.Layout.BASIC)


def shape(text: str) -> str:
    if RAQM or not any("\u0600" <= c <= "\u06ff" for c in text):
        return text
    import arabic_reshaper
    from bidi.algorithm import get_display
    return get_display(arabic_reshaper.reshape(text))


def clean(text: str, fallback: str) -> str:
    """يحول الحروف المزخرفة إلى عادية ويحذف ما لا يدعمه الخط."""
    text = unicodedata.normalize("NFKC", text)
    kept = "".join(c for c in text if " " <= c <= "\u024f" or "\u0600" <= c <= "\u06ff").strip()
    return kept or fallback


def write(draw, xy, text, size, fill=WHITE, anchor="ra", face="DejaVuSans", max_w=None):
    f = font(size, face, text)
    if max_w and draw.textlength(shape(text), font=f) > max_w:
        while text and draw.textlength(shape(text + "…"), font=f) > max_w:
            text = text[:-1]
        text += "…"
    draw.text(xy, shape(text), font=f, fill=fill, anchor=anchor)


def open_image(data: bytes | None):
    if not data:
        return None
    try:
        return Image.open(io.BytesIO(data)).convert("RGB")
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def duration(joined: datetime | None) -> str:
    if not joined:
        return "غير متوفرة"
    now = datetime.now(timezone.utc)
    d = relativedelta(now, joined)
    return f"{d.years} سنة  •  {d.months} شهر  •  {d.days} يوم"


def remaining(expires: datetime | None) -> str:
    if not expires:
        return "غير محدد"
    days = math.ceil((expires - datetime.now(timezone.utc)).total_seconds() / 86400)
    if days <= 0:
        return "منتهي"
    return {1: "بعد يوم", 2: "بعد يومين"}.get(days, f"بعد {days} أيام")


def emblem(img, center, r):
    d = ImageDraw.Draw(img)
    x, y = center
    logo = ASSETS / "logo.png"
    if logo.exists():
        pic = ImageOps.contain(Image.open(logo).convert("RGBA"), (r * 2, r * 2))
        img.paste(pic, (x - pic.width // 2, y - pic.height // 2), pic)
        return
    d.ellipse((x - r, y - r, x + r, y + r), outline=SKY, width=3)
    d.ellipse((x - r + 7, y - r + 7, x + r - 7, y + r - 7), outline=SNOW, width=1)
    write(d, center, "RAV", int(r * .6), anchor="mm", face="DejaVuSerif-Bold")


def background() -> Image.Image:
    img = Image.new("RGB", (W, H), BLACK)
    lines = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(lines)
    for i in range(48):  # نقوش أمنية مثل الجوازات الحقيقية
        pts = [(x, i * 17 + 14 * math.sin(x / 55 + i * .55)) for x in range(0, W + 8, 8)]
        d.line(pts, fill=(*SKY, 16), width=1)
    for r in range(40, 330, 14):
        d.ellipse((860 - r, 500 - r, 860 + r, 500 + r), outline=(*SKY, 11))
    img.paste(lines, (0, 0), lines)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((16, 16, W - 16, H - 16), 26, outline=SKY, width=3)
    d.rounded_rectangle((28, 28, W - 28, H - 28), 18, outline=(80, 94, 108), width=1)
    return img


def render(data: PassportData, years: list[int]) -> Image.Image:
    img = background()
    d = ImageDraw.Draw(img)
    number = f"RAV-{str(data.user_id)[-8:]}"

    emblem(img, (94, 92), 44)
    write(d, (158, 58), "RAV PASSPORT", 44, anchor="la", face="DejaVuSerif-Bold")
    write(d, (160, 112), "OFFICIAL MEMBERSHIP DOCUMENT", 15, SKY, "la")
    write(d, (1152, 58), "المديرية العامة للجوازات", 34, SNOW, face="DejaVuSans-Bold")
    write(d, (1152, 110), number, 18, SKY, face="DejaVuSansMono")

    box = (1110, 160)
    banner = open_image(data.banner)
    if banner:
        banner = ImageEnhance.Brightness(ImageOps.fit(banner, box)).enhance(.68)
    else:
        banner = Image.new("RGB", box, (24, 30, 38))
        write(ImageDraw.Draw(banner), (555, 80), "R  A  V", 80, (44, 56, 68), "mm", "DejaVuSerif-Bold")
    img.paste(banner, (45, 148))
    d.rectangle((45, 148, 1155, 308), outline=SKY, width=1)

    avatar = open_image(data.avatar)
    photo = ImageOps.fit(avatar, (270, 320)) if avatar else Image.new("RGB", (270, 320), (40, 48, 58))
    if not avatar:
        write(ImageDraw.Draw(photo), (135, 160), "NO PHOTO", 26, SNOW, "mm")
    d.rectangle((62, 262, 346, 596), fill=SNOW)
    img.paste(photo, (69, 269))

    def field(x, y, label, value, max_w):
        write(d, (x, y), label, 18, SKY)
        write(d, (x, y + 28), value, 26, max_w=max_w)
        d.line((x - max_w, y + 70, x, y + 70), fill=(52, 64, 76))

    joined = data.joined_at.strftime("%Y-%m-%d") if data.joined_at else "غير متوفر"
    field(1152, 332, "اسم العرض", clean(data.display_name, data.username), 370)
    field(750, 332, "اسم المستخدم", data.username, 370)
    field(1152, 420, "معرف Discord", str(data.user_id), 370)
    field(750, 420, "تاريخ الانضمام", joined, 370)
    field(1152, 508, "مدة العضوية", duration(data.joined_at), 370)
    tag = clean(data.tag, "يوجد") if data.tag else "لا يوجد"
    field(750, 508, "Discord Tag", tag, 370)
    field(1152, 596, "الوظيفة", clean(data.job or "", "غير محددة"), 370)
    field(750, 596, "تاريخ الانتهاء", remaining(data.expires_at), 370)

    name = "".join(c if c.isascii() and c.isalnum() else "<" for c in data.username.upper())
    for y, line in ((702, f"P<RAV<<{name}"), (736, f"{data.user_id}<RAV<<2026")):
        write(d, (62, y), line.ljust(58, "<")[:58], 30, SNOW, "la", "DejaVuSansMono")

    img = draw_stamps(img, years, range(len(years)))
    return img


COLORS = {"ذهبي": GOLD, "سماوي": SKY, "وردي": (244, 160, 200), "بنفسجي": (190, 160, 245),
          "احمر": RED, "أحمر": RED, "ازرق": (120, 170, 240), "أزرق": (120, 170, 240),
          "اخضر": (140, 214, 170), "أخضر": (140, 214, 170), "ابيض": WHITE, "أبيض": WHITE,
          "فضي": (200, 208, 218), "برتقالي": (240, 172, 112)}


def stamp_mark(mark, side: int) -> Image.Image:
    """mark: سنة أو vip أو expired أو {"name", "color"} لختم فعالية."""
    size, c = 290, 145
    img = Image.new("RGBA", (size, size))
    d = ImageDraw.Draw(img)
    bottom = "RAV"
    if isinstance(mark, dict):
        color, title, middle, angle = COLORS.get(mark["color"], SKY), clean(mark["name"], "فائز"), "EVENT", -6
    elif mark == "expired":
        color, title, middle, angle = RED, "جواز منتهي", "EXPIRED", 14
    elif mark == "vip":
        color, title, middle, angle = PINK, "داعم", "EST. 2026", 7
    else:
        color, title, middle = {2025: GOLD}.get(mark, SKY), "تم الختم", f"EST. {mark}"
        angle = -10 if mark == 2025 else 12
    ink = (*color, 255)
    d.ellipse((c - 132, c - 132, c + 132, c + 132), fill=(*BLACK, 100 if mark == "expired" else 170),
              outline=ink, width=8)
    d.ellipse((c - 112, c - 112, c + 112, c + 112), outline=ink, width=3)
    for a in range(0, 360, 10):
        x, y = c + 122 * math.cos(math.radians(a)), c + 122 * math.sin(math.radians(a))
        d.ellipse((x - 2, y - 2, x + 2, y + 2), fill=ink)
    px = 46
    while px > 22 and d.textlength(shape(title), font=font(px, "DejaVuSans-Bold", title)) > 190:
        px -= 2
    write(d, (c, c - 38), title, px, ink, "mm", "DejaVuSans-Bold")
    d.line((c - 75, c + 6, c + 75, c + 6), fill=ink, width=3)
    write(d, (c, c + 34), middle, 27, ink, "mm", "DejaVuSerif-Bold")
    write(d, (c, c + 74), bottom, 35, ink, "mm", "DejaVuSerif-Bold")
    rng = random.Random(2026)
    noise = Image.new("L", (size // 2, size // 2))
    noise.putdata([rng.choice((255, 255, 255, 235, 190, 120)) for _ in range((size // 2) ** 2)])
    img.putalpha(ImageChops.multiply(img.getchannel("A"), noise.resize((size, size))))
    img = img.resize((side, side), Image.Resampling.LANCZOS)
    return img.rotate(angle, resample=Image.Resampling.BICUBIC)


def layout(marks: list) -> list[tuple[int, int, int]]:
    """(x, y, القطر) لكل ختم، جنب بعض بدون تداخل."""
    if marks == ["expired"]:
        return [(600, 430, 470)]
    n = len(marks)
    if n <= 3:
        return [(990 - 240 * (n - 1 - i), 232, 230) for i in range(n)]
    slot = 785 // n
    return [(365 + slot * i + slot // 2, 232, min(slot - 4, 190)) for i in range(n)]


def draw_stamps(img: Image.Image, marks: list, indexes) -> Image.Image:
    out = img.copy()
    places = layout(marks)
    for i in indexes:
        x, y, side = places[i]
        stamp = stamp_mark(marks[i], side)
        out.paste(stamp, (x - side // 2, y - side // 2), stamp)
    return out


def to_png(img: Image.Image) -> io.BytesIO:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    buf.seek(0)
    return buf
