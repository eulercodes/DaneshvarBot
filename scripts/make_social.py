"""Render assets/social-preview.png (1280x640), the GitHub social preview.

    python scripts/make_social.py

Layout: brand column on the left, a pipeline panel cropped by the right and bottom edges,
and a floating Telegram message card. The panel is an illustrative mock, not a screenshot.
Needs Pillow and the DejaVu fonts (present on most Linux systems).
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parent.parent / "assets" / "social-preview.png"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

W, H, S = 1280, 640, 2
NAVY_TOP = (14, 27, 54)
NAVY_BOTTOM = (31, 56, 100)
TEAL = (56, 189, 178)
WHITE = (245, 248, 252)
MUTED = (160, 178, 205)
BLUE = (46, 83, 149)
SKY = (120, 150, 195)
RED = (200, 52, 52)
INK = (26, 40, 70)
SOFT = (96, 112, 140)


def font(path: str, size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, int(size * S))


def sc(box):
    return [v * S for v in box]


def rr(d, box, r, **kw):
    d.rounded_rectangle(sc(box), r * S, **kw)


def txt(d, xy, s, f, fill, anchor="la"):
    d.text((xy[0] * S, xy[1] * S), s, font=f, fill=fill, anchor=anchor)


def background() -> Image.Image:
    img = Image.new("RGB", (W * S, H * S))
    px = ImageDraw.Draw(img)
    for y in range(H * S):
        t = y / (H * S - 1)
        px.line(
            [(0, y), (W * S, y)],
            fill=tuple(int(NAVY_TOP[i] + (NAVY_BOTTOM[i] - NAVY_TOP[i]) * t) for i in range(3)),
        )
    grid = ImageDraw.Draw(img, "RGBA")
    step = 48 * S
    for x in range(0, W * S, step):
        grid.line([(x, 0), (x, H * S)], fill=(255, 255, 255, 10))
    for y in range(0, H * S, step):
        grid.line([(0, y), (W * S, y)], fill=(255, 255, 255, 10))
    return img


def cap(d, cx, cy, half, color=WHITE, accent=TEAL):
    """Graduation cap centred on (cx, cy); half is the half-width in output pixels."""
    u = half * S / 100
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


def app_icon(img, x, y, size):
    grad = Image.new("RGB", (size * S, size * S))
    gd = ImageDraw.Draw(grad)
    top, bottom = (24, 44, 88), (46, 83, 149)
    for i in range(size * S):
        t = i / (size * S - 1)
        gd.line([(0, i), (size * S, i)], fill=tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(3)))
    mask = Image.new("L", grad.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, size * S, size * S], int(size * 0.23) * S, fill=255)
    img.paste(grad, (x * S, y * S), mask)
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle(
        sc([x, y, x + size, y + size]), int(size * 0.23) * S, outline=(255, 255, 255, 45), width=S
    )
    cap(d, x + size / 2, y + size / 2 - 8, size * 0.34)


def fit_font(path, text, max_w, start):
    size = start
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    while size > 20:
        f = font(path, size)
        if probe.textlength(text, font=f) / S <= max_w:
            return f
        size -= 2
    return font(path, 20)


def chips(d, x, y, labels):
    for label in labels:
        f = font(FONT, 15)
        wlen = int(d.textlength(label, font=f) / S) + 28
        rr(d, (x, y, x + wlen, y + 34), 17, outline=(120, 150, 195), width=S)
        txt(d, (x + wlen / 2, y + 17), label, f, MUTED, "mm")
        x += wlen + 10


def panel(img):
    """Light pipeline panel, cropped by the right and bottom edges."""
    d = ImageDraw.Draw(img)
    rr(d, [660, 92, W + 60, H + 60], 20, fill=(240, 243, 248))
    grid = (222, 227, 237)
    txt(d, (678, 104), "Daneshvar  Pipeline", font(FONT_BOLD, 15), INK)

    txt(d, (780, 150), "Applications by status", font(FONT_BOLD, 11), INK, "ma")
    cx, cy, R, r = 800, 232, 62, 40
    parts = [
        ("Researching", 38, BLUE),
        ("Waiting", 26, TEAL),
        ("Replied", 18, SKY),
        ("Submitted", 12, (31, 56, 100)),
        ("Interview", 6, RED),
    ]
    a0 = -90
    for _, pct, col in parts:
        a1 = a0 + pct * 3.6
        d.pieslice(sc([cx - R, cy - R, cx + R, cy + R]), a0, a1, fill=col)
        a0 = a1
    d.ellipse(sc([cx - r, cy - r, cx + r, cy + r]), fill=(240, 243, 248))
    txt(d, (cx, cy - 6), "42", font(FONT_BOLD, 20), INK, "mm")
    txt(d, (cx, cy + 14), "professors", font(FONT, 9), SOFT, "mm")
    ly = 188
    for label, pct, col in parts:
        d.ellipse(sc([882, ly + 3, 890, ly + 11]), fill=col)
        txt(d, (896, ly), f"{label}  {pct}%", font(FONT, 10), SOFT)
        ly += 19

    txt(d, (1010, 150), "Outreach funnel", font(FONT_BOLD, 11), INK)
    bars = [
        ("Tracked", 42, BLUE),
        ("Contacted", 31, TEAL),
        ("Replied", 17, SKY),
        ("Positive", 9, (31, 56, 100)),
        ("Submitted", 5, RED),
    ]
    by = 178
    for label, n, col in bars:
        txt(d, (1010, by), label, font(FONT, 9), SOFT)
        rr(d, [1075, by + 1, 1235, by + 13], 3, fill=grid)
        rr(d, [1075, by + 1, 1075 + 160 * n / 42, by + 13], 3, fill=col)
        by += 24

    txt(d, (678, 330), "Outreach per week  last 8 weeks", font(FONT_BOLD, 11), INK)
    vals = [3, 5, 4, 8, 6, 9, 7, 10]
    base_y, top_y = 470, 350
    for i in range(5):
        d.line(sc([678, top_y + i * 30, 1000, top_y + i * 30]), fill=grid, width=S)
    for i, v in enumerate(vals):
        x0 = 690 + i * 39
        h = 120 * v / 10
        rr(d, [x0, base_y - h, x0 + 22, base_y], 3, fill=TEAL)
        rr(d, [x0 + 22, base_y - h * 0.45, x0 + 32, base_y], 3, fill=BLUE)

    txt(d, (1030, 330), "Next deadlines", font(FONT_BOLD, 11), INK)
    items = [
        ("TU Munich", "5d", RED),
        ("ETH Zurich", "12d", SKY),
        ("KTH Stockholm", "19d", TEAL),
        ("Politecnico", "26d", TEAL),
    ]
    iy = 356
    for name, days, col in items:
        rr(d, [1030, iy, 1260, iy + 30], 7, fill=(229, 234, 243))
        d.ellipse(sc([1040, iy + 11, 1048, iy + 19]), fill=col)
        txt(d, (1056, iy + 8), name, font(FONT, 11), INK)
        txt(d, (1210, iy + 8), days, font(FONT_BOLD, 11), SOFT, "ra")
        iy += 38


def floating_card(img):
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(sc([566, 362, 906, 632]), 24 * S, fill=(0, 0, 0, 130))
    shadow = shadow.filter(ImageFilter.GaussianBlur(14 * S))
    img.paste(shadow, (0, 0), shadow)
    d = ImageDraw.Draw(img)
    rr(d, [560, 340, 900, 608], 24, fill=(20, 36, 68), outline=(86, 112, 160), width=2 * S // 2)
    rr(d, [782, 358, 880, 392], 17, fill=BLUE)
    txt(d, (831, 375), "/today", font(FONT_BOLD, 16), WHITE, "mm")
    rr(d, [578, 404, 882, 590], 16, fill=(27, 46, 84))
    txt(d, (594, 420), "Wed 09 Dec", font(FONT_BOLD, 18), WHITE)
    rows = [
        ("!", "Overdue reminders", "2", (255, 118, 118)),
        ("", "Deadlines in 14d", "1", (200, 212, 232)),
        ("", "No reply 7+ days", "3", (200, 212, 232)),
        ("+", "Positive replies", "4", TEAL),
    ]
    y = 456
    for mark, label, val, col in rows:
        txt(d, (594, y), f"{mark or ' '} {label}", font(MONO, 15), col)
        txt(d, (866, y), val, font(MONO, 15), col, "ra")
        y += 31


def main() -> None:
    img = background()
    panel(img)
    app_icon(img, 68, 104, 110)
    d = ImageDraw.Draw(img)
    txt(d, (66, 216), "Daneshvar", fit_font(FONT_BOLD, "Daneshvar", 520, 84), WHITE)
    sub = font(FONT, 34)
    txt(d, (68, 322), "Telegram bot for", sub, MUTED)
    txt(d, (68, 366), "grad applications", sub, MUTED)
    small = font(FONT, 19)
    txt(d, (68, 440), "Professors, outreach and deadlines:", small, MUTED)
    txt(d, (68, 468), "a shared catalog, a private tracker.", small, MUTED)
    chips(ImageDraw.Draw(img), 68, 520, ["Telegram", "PostgreSQL", "Self-hosted"])
    floating_card(img)
    out = img.resize((W, H), Image.LANCZOS)
    out.save(OUT, optimize=True)
    print("wrote", OUT, out.size)


if __name__ == "__main__":
    main()
