"""Regenerate the README banner, social preview and logo.

    python scripts/make_assets.py

Needs Pillow and the DejaVu Sans fonts (present on most Linux systems).
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "assets"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

NAVY_TOP = (14, 27, 54)
NAVY_BOTTOM = (31, 56, 100)
TEAL = (56, 189, 178)
WHITE = (245, 248, 252)
MUTED = (160, 178, 205)
S = 2  # supersampling factor


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size * S)


def gradient(w: int, h: int) -> Image.Image:
    img = Image.new("RGB", (w * S, h * S))
    px = ImageDraw.Draw(img)
    for y in range(h * S):
        t = y / (h * S - 1)
        px.line(
            [(0, y), (w * S, y)],
            fill=tuple(int(NAVY_TOP[i] + (NAVY_BOTTOM[i] - NAVY_TOP[i]) * t) for i in range(3)),
        )
    grid = ImageDraw.Draw(img, "RGBA")
    step = 48 * S
    for x in range(0, w * S, step):
        grid.line([(x, 0), (x, h * S)], fill=(255, 255, 255, 10))
    for y in range(0, h * S, step):
        grid.line([(0, y), (w * S, y)], fill=(255, 255, 255, 10))
    return img


def cap(d: ImageDraw.ImageDraw, cx: int, cy: int, size: int, color=WHITE, accent=TEAL) -> None:
    """Graduation cap centred on (cx, cy); size is the half-width in output pixels."""
    u = size * S / 100
    cx, cy = cx * S, cy * S
    board = [(cx, cy - 38 * u), (cx + 100 * u, cy - 4 * u), (cx, cy + 30 * u), (cx - 100 * u, cy - 4 * u)]
    base = [
        (cx - 52 * u, cy + 8 * u),
        (cx, cy + 30 * u),
        (cx + 52 * u, cy + 8 * u),
        (cx + 52 * u, cy + 50 * u),
        (cx, cy + 68 * u),
        (cx - 52 * u, cy + 50 * u),
    ]
    d.polygon(base, fill=accent)
    d.polygon(board, fill=color)
    d.line([(cx + 82 * u, cy - 2 * u), (cx + 82 * u, cy + 52 * u)], fill=accent, width=int(5 * u))
    d.ellipse([cx + 74 * u, cy + 50 * u, cx + 90 * u, cy + 66 * u], fill=accent)


def rounded(d, box, r, fill=None, outline=None, width=1):
    x0, y0, x1, y1 = [v * S for v in box]
    d.rounded_rectangle([x0, y0, x1, y1], r * S, fill=fill, outline=outline, width=width * S)


def text(d, xy, s, f, fill=WHITE, anchor="la"):
    d.text((xy[0] * S, xy[1] * S), s, font=f, fill=fill, anchor=anchor)


def digest_card(d, x, y, w, h):
    rounded(d, (x, y, x + w, y + h), 18, fill=(255, 255, 255, 235))
    ink, soft, red = (26, 40, 70), (96, 112, 140), (200, 52, 52)
    text(d, (x + 22, y + 18), "Daneshvar digest  Wed 09 Dec", font(FONT_BOLD, 15), ink)
    rows = [
        ("Overdue reminders (2)", red, "Dr. Rahimi, Sharif University"),
        ("Deadlines soon (1)", ink, "Prof. Weber, TU Munich: 5d"),
        ("No reply for 7+ days (3)", ink, "Dr. Chen, ETH Zurich (9d)"),
    ]
    yy = y + 56
    for head, color, line in rows:
        text(d, (x + 22, yy), head, font(FONT_BOLD, 14), color)
        text(d, (x + 22, yy + 22), line, font(FONT, 13), soft)
        yy += 56
    bx = x + 22
    for label in ("Contacted", "Reply >", "Snooze"):
        wlen = 22 + 9 * len(label)
        rounded(d, (bx, y + h - 46, bx + wlen, y + h - 16), 8, fill=(31, 56, 100))
        text(d, (bx + wlen / 2, y + h - 31), label, font(FONT, 12), WHITE, "mm")
        bx += wlen + 8


def chips(d, x, y, labels):
    for label in labels:
        f = font(FONT, 15)
        wlen = int(d.textlength(label, font=f) / S) + 28
        rounded(d, (x, y, x + wlen, y + 34), 17, outline=(120, 150, 195), width=1)
        text(d, (x + wlen / 2, y + 17), label, f, MUTED, "mm")
        x += wlen + 10


def make_banner(w=1280, h=320, name="banner.png", big=False):
    img = gradient(w, h)
    d = ImageDraw.Draw(img, "RGBA")
    cap(d, 120 if not big else 130, h // 2 - 10 if not big else h // 2 - 20, 68 if not big else 62)
    tx = 230 if not big else 215
    ty = 70 if not big else 175
    text(d, (tx, ty), "Daneshvar", font(FONT_BOLD, 64 if not big else 76), WHITE)
    text(d, (tx + 4, ty + 82), "Telegram bot for grad applications", font(FONT, 24), MUTED)
    if big:
        text(d, (tx + 4, ty + 118), "Professors, outreach and deadlines,", font(FONT, 18), MUTED)
        text(d, (tx + 4, ty + 144), "kept in your own Google Sheet.", font(FONT, 18), MUTED)
        chips(d, tx + 4, ty + 196, ["Telegram", "Google Sheets", "Self-hosted", "MIT"])
        digest_card(d, 850, 170, 380, 300)
        text(d, (tx + 4, h - 60), "github.com/eulercodes/DaneshvarBot", font(MONO, 18), TEAL)
    else:
        text(
            d,
            (tx + 4, ty + 118),
            "Track professors, outreach and deadlines in your own Google Sheet.",
            font(FONT, 18),
            MUTED,
        )
        chips(d, tx + 4, ty + 168, ["Telegram", "Google Sheets", "Self-hosted", "MIT"])
    out = img.resize((w, h), Image.LANCZOS)
    out.save(OUT / name, optimize=True)


def make_logo(size=512):
    img = gradient(size, size)
    d = ImageDraw.Draw(img, "RGBA")
    cap(d, size // 2, size // 2 - 20, int(size * 0.34))
    out = img.resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size, size], size // 5, fill=255)
    out.putalpha(mask)
    out.save(OUT / "logo.png", optimize=True)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    make_banner()
    make_banner(1280, 640, "social-preview.png", big=True)
    make_logo()
    print("assets written to", OUT)
