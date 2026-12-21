#!/usr/bin/env python3
"""Makes the two small 'Featured' GIF cards. Run by hand only; CI never runs this.

  python3 tools/make_media.py [treemap] [cinematic-city]   (all by default; needs Pillow and ffmpeg on PATH or in ~/.local/bin)

Sources are the projects' own published media, read from sibling checkouts:
  ../TreeMap-Disk-Visualizer/docs/media/drill.gif
  ../cinematic-city/delivery/Cinematic_City_4K_24fps.mp4  (also a release asset of cinematic-city-blender)

Each card is made twice. Its rounded outer corners are blended into GitHub's own page colour
(white, or #0d1117 in dark mode), because a GIF can only be fully see-through or fully solid.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SIBLINGS = os.path.dirname(ROOT)
OUT = os.path.join(ROOT, "assets", "media")
FONT = "/System/Library/Fonts/SFNS.ttf"

W, H = 600, 432          # output size; shown at about 405 px wide, so 1.5x for sharp screens
SS = 2                   # supersampling for smooth corners and text
PAD, MEDIA_H = 16, 316
CARD_R, MEDIA_R = 36, 24


@dataclass(frozen=True)
class Look:
    suffix: str
    page: str
    card: str
    fg: str


@dataclass(frozen=True)
class Card:
    name: str
    title: str
    subtitle: str
    source: str
    ffmpeg_in: list[str]
    crop: tuple[float, float, float, float]  # left, top, right, bottom as shares of the source frame
    fps: int
    looks: tuple[Look, Look]
    dither: str = "sierra2_4a"   # error diffusion: best for flat UI
    colors: int = 256
    prefilter: str = ""          # ffmpeg filters applied while extracting, e.g. a denoise
    scale: float = 1.0           # output size relative to W x H; the README shows both cards at one width


CARDS = (
    Card("treemap", "TreeMap", "See what's eating your disk",
         os.path.join(SIBLINGS, "TreeMap-Disk-Visualizer", "docs", "media", "drill.gif"),
         [], (0.178, 0.095, 0.972, 0.92), 12,
         (Look("", "#ffffff", "#d6e3ff", "#001b3e"), Look("-dark", "#0d1117", "#284777", "#d6e3ff"))),
    Card("cinematic-city", "Cinematic City", "An 8K film of Manhattan, built with code",
         os.path.join(SIBLINGS, "cinematic-city", "delivery", "Cinematic_City_4K_24fps.mp4"),
         ["-ss", "1", "-t", "2.5"], (0.0, 0.0, 1.0, 1.0), 8,
         (Look("", "#ffffff", "#fad8fd", "#28132e"), Look("-dark", "#0d1117", "#573e5c", "#fad8fd")),
         dither="bayer:bayer_scale=3", colors=128, scale=0.8,
         prefilter="scale=1280:-2,hqdn3d=8:6:12:10"),  # grain defeats GIF compression; ordered dither suits a moving camera
)


def tool(name: str) -> str:
    found = shutil.which(name) or os.path.expanduser(f"~/.local/bin/{name}")
    if not os.path.exists(found):
        raise SystemExit(f"{name} not found")
    return found


def font(size: int, weight: str) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(FONT, size * SS)
    f.set_variation_by_name(weight)
    return f


def extract(card: Card, tmp: str) -> list[str]:
    frames = os.path.join(tmp, f"{card.name}-src")
    os.makedirs(frames)
    subprocess.run([tool("ffmpeg"), "-v", "error", *card.ffmpeg_in, "-i", card.source,
                    "-vf", ",".join(f for f in (card.prefilter, f"fps={card.fps}") if f), os.path.join(frames, "%03d.png")], check=True)
    return sorted(os.path.join(frames, f) for f in os.listdir(frames))


def cover(img: Image.Image, crop: tuple[float, float, float, float], w: int, h: int) -> Image.Image:
    l, t, r, b = crop
    img = img.crop((int(l * img.width), int(t * img.height), int(r * img.width), int(b * img.height)))
    scale = max(w / img.width, h / img.height)
    img = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def frame(src: str, card: Card, look: Look) -> Image.Image:
    s = SS
    canvas = Image.new("RGB", (W * s, H * s), look.page)
    mask = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W * s - 1, H * s - 1), CARD_R * s, fill=255)
    canvas.paste(Image.new("RGB", canvas.size, look.card), mask=mask)

    mw, mh = (W - 2 * PAD) * s, MEDIA_H * s
    media = cover(Image.open(src).convert("RGB"), card.crop, mw, mh)
    mmask = Image.new("L", (mw, mh), 0)
    ImageDraw.Draw(mmask).rounded_rectangle((0, 0, mw - 1, mh - 1), MEDIA_R * s, fill=255)
    canvas.paste(media, (PAD * s, PAD * s), mmask)

    d = ImageDraw.Draw(canvas)
    d.text((28 * s, (PAD + MEDIA_H + 18) * s), card.title, font=font(30, "Medium"), fill=look.fg)
    d.text((28 * s, (PAD + MEDIA_H + 58) * s), card.subtitle, font=font(19, "Regular"), fill=look.fg)
    cx, cy, r = (W - 52) * s, (PAD + MEDIA_H + 50) * s, 22 * s  # an "open" button: the card links to the repo
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=look.fg)
    d.text((cx, cy), "\u2197", font=font(22, "Semibold"), fill=look.card, anchor="mm")
    return canvas.resize((round(W * card.scale), round(H * card.scale)), Image.LANCZOS)


def encode(frames_dir: str, card: Card, out: str) -> None:
    subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-framerate", str(card.fps), "-i", os.path.join(frames_dir, "%03d.png"),
                    "-vf", f"split[a][b];[a]palettegen=max_colors={card.colors}:stats_mode=diff[p];"
                           f"[b][p]paletteuse=dither={card.dither}:diff_mode=rectangle",
                    "-loop", "0", out], check=True)


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        wanted = set(sys.argv[1:])
        for card in CARDS:
            if wanted and card.name not in wanted:
                continue
            if not os.path.exists(card.source):
                raise SystemExit(f"missing source: {card.source}")
            sources = extract(card, tmp)
            for look in card.looks:
                frames_dir = os.path.join(tmp, f"{card.name}{look.suffix}")
                os.makedirs(frames_dir)
                for i, src in enumerate(sources, 1):
                    frame(src, card, look).save(os.path.join(frames_dir, f"{i:03d}.png"))
                out = os.path.join(OUT, f"{card.name}{look.suffix}.gif")
                encode(frames_dir, card, out)
                print(f"{os.path.relpath(out, ROOT)}: {len(sources)} frames, {os.path.getsize(out) // 1024} KB")


if __name__ == "__main__":
    main()
    sys.exit(0)
