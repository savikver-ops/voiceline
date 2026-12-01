"""Redraw the original pictograms, app mark and voice ribbons (development only)."""
from math import cos, pi, sin
from pathlib import Path
import sys
from PIL import Image, ImageColor, ImageDraw

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from artwork import CELL, GLYPHS, ROLES, SIGNAL_SIZE, SURFACES, THEME_ORDER, TILE
from interface import THEMES


def glyph(name):
    scale = 8
    mask = Image.new("L", (24 * scale, 24 * scale))
    draw = ImageDraw.Draw(mask)

    def xy(values):
        return tuple(round(v * scale) for v in values)

    def stroke(points):
        pen = 1.65
        coords = [xy(p) for p in points]
        draw.line(coords, fill=255, width=round(pen * scale), joint="curve")
        for x, y in (points[0], points[-1]):
            r = pen / 2
            draw.ellipse(xy((x-r, y-r, x+r, y+r)), fill=255)

    def box(bounds, radius=2, fill=False):
        draw.rounded_rectangle(xy(bounds), radius=radius*scale, outline=255,
                               fill=255 if fill else None, width=round(1.7*scale))

    if name == "mic":
        box((9, 2.5, 15, 14), 3)
        draw.arc(xy((5, 4, 19, 18)), 0, 180, fill=255, width=round(1.7*scale))
        stroke([(12, 18), (12, 21)])
        stroke([(8.5, 21), (15.5, 21)])
    elif name == "stop":
        box((5, 5, 19, 19), 2.7, True)
    elif name == "settings":
        ring = []
        for i in range(8):
            for d, r in ((-.48, 7.3), (-.25, 9.5), (.25, 9.5), (.48, 7.3)):
                angle = (i + d)*pi/4
                ring.append((12+r*cos(angle), 12+r*sin(angle)))
        stroke(ring + [ring[0]])
        draw.ellipse(xy((8.8, 8.8, 15.2, 15.2)), outline=255, width=13)
    elif name == "copy":
        box((8, 8, 20, 21))
        stroke([(5.5, 16), (4, 16), (4, 4), (15.5, 4), (15.5, 5.5)])
    elif name == "text":
        box((4, 2.8, 20, 21.2))
        for y, end in ((8, 16), (12, 16), (16, 13)):
            stroke([(8, y), (end, y)])
    elif name == "chip":
        box((6, 6, 18, 18)); box((9.5, 9.5, 14.5, 14.5), 1)
        for t in (9, 15):
            for pair in ([(t, 3), (t, 6)], [(t, 18), (t, 21)],
                         [(3, t), (6, t)], [(18, t), (21, t)]):
                stroke(pair)
    elif name == "download":
        stroke([(12, 3), (12, 14)]); stroke([(7.8, 10.1), (12, 14.5), (16.2, 10.1)])
        stroke([(4.5, 15.5), (4.5, 20), (19.5, 20), (19.5, 15.5)])
    elif name == "trash":
        stroke([(4, 6.5), (20, 6.5)]); box((9, 3, 15, 6.5), 1)
        stroke([(6, 7), (7.2, 20.5), (16.8, 20.5), (18, 7)])
        for x in (10, 14):
            stroke([(x, 10), (x, 17)])
    elif name == "check":
        stroke([(4, 12.5), (9.5, 17.5), (20, 6.5)])
    elif name == "sliders":
        for y, cx in ((6.5, 9), (12, 16), (17.5, 7)):
            stroke([(3, y), (cx-2, y)]); stroke([(cx+2, y), (21, y)])
            draw.ellipse(xy((cx-2,y-2,cx+2,y+2)), outline=255,width=11)
    elif name == "layers":
        stroke([(3, 8), (12, 3.5), (21, 8), (12, 12.5), (3, 8)])
        for y in (12, 16.3):
            stroke([(3, y), (12, y+4.5), (21, y)])
    elif name == "keyboard":
        box((2, 5, 22, 19))
        for x in (6, 10, 14, 18):
            stroke([(x, 9), (x+.5, 9)])
        stroke([(7, 14), (17, 14)])
    elif name == "arrow":
        stroke([(6, 12), (18, 12)]); stroke([(13, 7), (18, 12), (13, 17)])
    elif name == "warning":
        stroke([(12, 3), (22, 20), (2, 20), (12, 3)])
        stroke([(12, 9), (12, 13)]); stroke([(12, 16), (12, 16.2)])
    return mask.resize((CELL, CELL), Image.Resampling.LANCZOS)


def app_mark():
    size = 768
    mark = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(mark)
    def coords(*v): return tuple(round(i * size / 64) for i in v)
    draw.rounded_rectangle(coords(2, 2, 62, 62), radius=round(size * 0.25), fill="#1C3A78")
    draw.rounded_rectangle(coords(3, 3, 61, 58), radius=round(size * 0.24), fill="#315ECC")
    for i, height in enumerate((9, 17, 26, 36, 24, 16, 8)):
        x = 14 + i * 6
        draw.rounded_rectangle(coords(x-2, 31-height/2, x+2, 31+height/2),
                               radius=size // 32, fill="#BED0FF" if i in (0, 6) else "#F5F8FF")
    return mark


def save_app_icons():
    mark = app_mark()
    mark.resize((80, 80), Image.Resampling.LANCZOS).save(PROJECT / "dictation.png")
    sizes = [16, 20, 24, 28, 32, 36, 40, 48, 64, 128, 256]
    mark.save(PROJECT / "dictation.ico", sizes=[(i, i) for i in sizes],
              append_images=[small_voice_mark(size) for size in sizes if size <= 48])
    save_tray_icon()


def small_voice_mark(size):
    scale = 8
    image = Image.new("RGBA", (size * scale, size * scale))
    draw = ImageDraw.Draw(image)

    def coords(*values):
        return tuple(round(value * size * scale / 16) for value in values)

    draw.rounded_rectangle(coords(0.65, 0.65, 15.35, 15.35), radius=coords(3.8)[0],
                           fill="#2656C2")
    image = image.resize((size, size), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(image)
    bars = ((4.5, 4), (8, 9), (11.5, 6)) if size <= 32 else (
        (3, 3), (5.5, 6), (8, 10), (10.5, 7), (13, 4))
    width = max(2, round(size * 1.65 / 16))
    for x, height in bars:
        left = round(x * size / 16 - width / 2)
        top = round((8 - height / 2) * size / 16)
        bottom = top + round(height * size / 16) - 1
        draw.rounded_rectangle((left, top, left + width - 1, bottom),
                               radius=max(1, width // 3), fill="#FFFFFF")
    return image


def save_tray_icon():
    frames = [small_voice_mark(size) for size in (16, 20, 24, 28, 32, 36, 40, 48, 64)]
    frames[-1].save(PROJECT / "dictation-tray.ico", sizes=[frame.size for frame in frames],
                    append_images=frames[:-1])


def ribbon(colors):
    w, h = SIGNAL_SIZE
    scale = 3
    panel = Image.new("RGB", (w*scale,h*scale), colors.surface)
    draw = ImageDraw.Draw(panel)
    base = ImageColor.getrgb(colors.surface)
    accent = ImageColor.getrgb(colors.accent)
    for i in range(29):
        t = i / 28
        points = []
        for px in range(w):
            x = px / (w-1)
            envelope = sin(pi*x)**0.78
            v = (0.53*sin(2*pi*x*1.35 + t*2.7) +
                 0.41*cos(2*pi*x*2.0 - t*1.65) + (t-.5)*0.45)
            points.append((px*scale, (h*.5 + 53*envelope*v)*scale))
        strength = .37 + .57*(.5+.5*cos(t*2*pi))
        ink = tuple(round(a+(b-a)*strength) for a,b in zip(base,accent))
        draw.line(points, fill=ink, width=3)
    return panel.resize((w,h), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    atlas = Image.new("RGBA", (CELL*len(GLYPHS), CELL*len(ROLES)*len(THEME_ORDER)))
    waves = Image.new("RGB", (SIGNAL_SIZE[0], SIGNAL_SIZE[1]*len(THEME_ORDER)))
    surfaces = Image.new("RGBA", (TILE * len(SURFACES), TILE * len(THEME_ORDER)))
    masks = [glyph(name) for name in GLYPHS]
    for i, theme in enumerate(THEME_ORDER):
        c = THEMES[theme]
        inks = (c.foreground, c.accent, c.accent_ink, c.muted, c.recording, c.success)
        for j, ink in enumerate(inks):
            for k, mask in enumerate(masks):
                tile = Image.new("RGBA", mask.size, ink)
                tile.putalpha(mask)
                atlas.paste(tile, (k*CELL, (i*len(ROLES)+j)*CELL))
        waves.paste(ribbon(c), (0,i*SIGNAL_SIZE[1]))
        bright = Image.blend(Image.new("RGB",(1,1),c.accent),
                             Image.new("RGB",(1,1),c.foreground), 0.13).getpixel((0,0))
        for column, (fill, edge) in enumerate(((c.surface,c.border), (c.control,c.control),
                                                (c.hover,c.hover), (c.accent,c.accent),
                                                (bright,bright), (c.recording,c.recording),
                                                (None,None))):
            tile = Image.new("RGBA", (TILE*4, TILE*4))
            if fill:
                ImageDraw.Draw(tile).rounded_rectangle((0,0,TILE*4-1,TILE*4-1), radius=32,
                                                      fill=fill, outline=edge, width=4)
            surfaces.paste(tile.resize((TILE,TILE), Image.Resampling.LANCZOS), (column*TILE,i*TILE))
    surfaces.save(PROJECT/'surfaces.png', optimize=True)
    atlas.save(PROJECT/'voice-icons.png', optimize=True)
    waves.quantize(colors=192, dither=Image.Dither.NONE).save(PROJECT/'signal-panels.png', optimize=True)
    save_app_icons()
