#!/usr/bin/env python3
"""Render title card, end card and caption overlays for the Foreman demo video.
Style matches dashboard + deck: bg #0F1114, accent #FF8A2A, Noto Sans / Noto Sans Mono."""
from PIL import Image, ImageDraw, ImageFont

W, H = 1600, 900
BG = (15, 17, 20)
PANEL = (23, 26, 31)
TEXT = (232, 230, 225)
MUTE = (154, 160, 168)
ACC = (255, 138, 42)
ACC2 = (255, 176, 102)
FD = "/usr/share/fonts/truetype/noto/"

def font(name, size):
    return ImageFont.truetype(FD + name, size)

def house(draw, x, y, s, color=ACC):
    p = [(12,2),(22,9),(22,22),(16,22),(16,14),(8,14),(8,22),(2,22),(2,9)]
    draw.polygon([(x + px*s/24, y + py*s/24) for px, py in p], fill=color)

def letterspaced(draw, xy, parts, fnt, spacing):
    """parts: list of (text, color). Returns end x."""
    x, y = xy
    for txt, color in parts:
        for ch in txt:
            draw.text((x, y), ch, font=fnt, fill=color)
            x += draw.textlength(ch, font=fnt) + spacing
    return x

def title_card(path, sub1, sub2, mono_line):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 14, H], fill=ACC)
    mark = 74
    house(d, 130, 300, mark)
    f_word = font("NotoSans-Bold.ttf", 88)
    letterspaced(d, (130 + mark + 28, 288), [("FORE", TEXT), ("MAN", ACC)], f_word, 10)
    f_sub = font("NotoSans-Regular.ttf", 34)
    d.text((134, 420), sub1, font=f_sub, fill=MUTE)
    if sub2:
        d.text((134, 470), sub2, font=f_sub, fill=MUTE)
    f_mono = font("NotoSansMono-Bold.ttf", 21)
    letterspaced(d, (134, 580), [(mono_line, ACC2)], f_mono, 3)
    im.save(path)

def caption(path, kick, head, sub=None):
    """Bottom-left caption card, transparent outside."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f_k = font("NotoSansMono-Bold.ttf", 20)
    f_h = font("NotoSans-Bold.ttf", 38)
    f_s = font("NotoSans-Regular.ttf", 25)
    pad_x, pad_y = 30, 22
    lines_h = []
    # measure
    kw = d.textlength(kick.upper(), font=f_k) + 3 * len(kick)
    hw = max(d.textlength(h, font=f_h) for h in head) if head else 0
    sw = d.textlength(sub, font=f_s) if sub else 0
    w = int(max(kw, hw, sw)) + pad_x * 2 + 14
    h = pad_y * 2 + 26 + 14 + len(head) * 50 + (40 if sub else 0)
    x0, y0 = 60, H - h - 56
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=14, fill=(23, 26, 31, 235),
                        outline=(42, 47, 55, 255), width=1)
    d.rectangle([x0, y0 + 12, x0 + 6, y0 + h - 12], fill=ACC)
    ty = y0 + pad_y
    letterspaced(d, (x0 + pad_x, ty), [(kick.upper(), ACC2)], f_k, 3)
    ty += 40
    for hl in head:
        d.text((x0 + pad_x, ty), hl, font=f_h, fill=TEXT)
        ty += 50
    if sub:
        d.text((x0 + pad_x, ty + 2), sub, font=f_s, fill=MUTE)
    im.save(path)

title_card("/tmp/work/vid/card-title.png",
           "Six procurement specialists that Amber can rely on,",
           "without a person checking every answer.",
           "KAYA AI GRAND CHALLENGE · TRACK 03: VERTICAL AGENTS")
title_card("/tmp/work/vid/card-end.png",
           "Agents you can check,",
           "and a person where it counts.",
           "OFFLINE · ~40 MS · $0 · PYTHON 3.10+ STDLIB")

caption("/tmp/work/vid/cap-problem.png", "The problem",
        ["A late switchgear or one missed", "exclusion costs weeks."],
        "The checking is still done by hand.")
caption("/tmp/work/vid/cap-run.png", "The conductor",
        ["One goal in. Six specialists,", "one shared envelope."])
caption("/tmp/work/vid/cap-memo.png", "The award memo",
        ["515,000 leveled, not 468,500 quoted."],
        "The gaps priced only from the other bids' own numbers.")
caption("/tmp/work/vid/cap-trust.png", "Trust",
        ["Every finding cites", "document, line and quote."],
        "No source: withheld, and handed to a person.")
caption("/tmp/work/vid/cap-history.png", "The check that matters",
        ["Quote: 38 weeks. History: 44.7 at p90."],
        "Past the 2027-09-15 need-by date.")
caption("/tmp/work/vid/cap-crash.png", "Restart safe",
        ["Crash after leveling, resume,", "nothing runs twice."])
caption("/tmp/work/vid/cap-gate.png", "The human gate",
        ["The award cannot be undone.", "A person decides."])
caption("/tmp/work/vid/cap-close.png", "Proof",
        ["Offline. ~40 ms. $0. 30 tests."],
        "A second dataset it was never tuned for.")
print("cards done")
