"""Renders Material You style SVG panels, in a light and a dark tonal palette.

Rules every panel keeps, because GitHub shows these files through <img>:
  * All content is visible on the first frame. Motion is decorative only (shapes turning).
  * No external fonts, images or links: an <img> SVG cannot load them.
  * Dates only, never times, so the hourly job commits only when a number really moved.
"""
from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass
from html import escape

from .data import Metrics, Repo

WIDTH = 880
TAGLINE = "Student builder shipping real products."
FONT = ('"Google Sans", "Google Sans Text", "Product Sans", Roboto, "SF Pro Display", '
        '-apple-system, "Segoe UI", Helvetica, Arial, sans-serif')
SHAPE_POINTS = 180
CARD_GAP = 14
HERO_TEXT_LIMIT = 590   # where the decorative shapes on the right begin
HERO_CHIP_MAX = 220
CARD_TEXT = 376         # usable text width inside a repo card
LEGEND_COLUMNS = 3


@dataclass(frozen=True)
class Tone:
    bg: str
    fg: str


@dataclass(frozen=True)
class Theme:
    suffix: str
    surface: str        # card background
    on_surface: str
    on_variant: str
    chip: str           # chip fill on top of a container
    tones: tuple[Tone, ...]  # primary, tertiary, green, peach, secondary, yellow
    heat: tuple[str, ...]    # contribution levels 0-4


LIGHT = Theme(
    suffix="", surface="#eef0f8", on_surface="#191c20", on_variant="#44474e", chip="#ffffffb3",
    tones=(Tone("#d6e3ff", "#001b3e"), Tone("#fad8fd", "#28132e"), Tone("#c4efd0", "#002111"),
           Tone("#ffdbcc", "#351000"), Tone("#dae2f9", "#131c2b"), Tone("#fbe7a6", "#231b00")),
    heat=("#dde1ec", "#aac7ff", "#7a9fe6", "#4a74c9", "#1f4aa0"),
)
DARK = Theme(
    suffix="-dark", surface="#1d2024", on_surface="#e2e2e9", on_variant="#c4c6d0", chip="#00000040",
    tones=(Tone("#284777", "#d6e3ff"), Tone("#573e5c", "#fad8fd"), Tone("#1f5133", "#c4efd0"),
           Tone("#723517", "#ffdbcc"), Tone("#3e4759", "#dae2f9"), Tone("#574500", "#fbe7a6")),
    heat=("#2b2f36", "#284777", "#3d63a8", "#6f97e0", "#aac7ff"),
)
THEMES = (LIGHT, DARK)

STYLE = (
    f"text{{font-family:{FONT}}}"
    ".spin{transform-box:fill-box;transform-origin:center;animation:spin 36s linear infinite}"
    ".spin.rev{animation-direction:reverse;animation-duration:28s}"
    ".spin.fast{animation-duration:20s}"
    "@keyframes spin{to{transform:rotate(360deg)}}"
    "@media (prefers-reduced-motion:reduce){.spin{animation:none}}"
)


# ------------------------------------------------------------------ text ----
def fmt(n: int) -> str:
    return f"{n:,}"


NARROW = set("ijlIft.,:;'|!()[]{} ")
WIDE = set("mwMW@%")


def char_width(c: str) -> float:
    """Rough advance width of one character as a share of the font size, erring wide."""
    if not c.isascii():
        return 1.0            # CJK, emoji, symbols
    if c in NARROW:
        return 0.32
    if c in WIDE:
        return 0.86
    if c.isupper():
        return 0.68
    if c.isdigit():
        return 0.58
    return 0.53


def text_width(text: str, size: float) -> float:
    return sum(char_width(c) for c in text) * size


def wrap(text: str, max_px: float, size: float, max_lines: int) -> list[str]:
    """Greedy word wrap measured in pixels, at most `max_lines` lines, ellipsis on overflow."""
    def fits(line: str) -> bool:
        return text_width(line, size) <= max_px

    words: list[str] = []
    for word in text.split():
        while not fits(word):
            cut = len(word) - 1
            while cut > 1 and not fits(word[:cut]):
                cut -= 1
            words.append(word[:cut])
            word = word[cut:]
        words.append(word)
    lines: list[str] = []
    for word in words:
        if lines and fits(f"{lines[-1]} {word}"):
            lines[-1] = f"{lines[-1]} {word}"
        else:
            lines.append(word)
    if len(lines) <= max_lines:
        return lines
    kept = lines[:max_lines]
    last = kept[-1]
    while last and not fits(last.rstrip() + "…"):
        last = last[:-1]
    kept[-1] = last.rstrip() + "…"
    return kept


def nice_date(iso: str) -> str:
    d = dt.date.fromisoformat(iso)
    return f"{d:%b} {d.day}, {d.year}"


# ---------------------------------------------------------------- shapes ----
def shape(cx: float, cy: float, r: float, lobes: int, depth: float) -> str:
    """A Material 3 'expressive' shape: a circle with `lobes` soft scallops."""
    pts = []
    for i in range(SHAPE_POINTS):
        a = 2 * math.pi * i / SHAPE_POINTS
        rr = r * (1 - depth + depth * math.cos(lobes * a))
        pts.append(f"{cx + rr * math.cos(a):.1f},{cy + rr * math.sin(a):.1f}")
    return "M" + "L".join(pts) + "Z"


def spinning(cx: float, cy: float, r: float, lobes: int, depth: float, fill: str, cls: str = "") -> str:
    return f'<path class="spin {cls}" d="{shape(cx, cy, r, lobes, depth)}" fill="{fill}"/>'


def svg(w: int, h: int, body: str, label: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
            f'role="img" aria-label="{escape(label)}"><style>{STYLE}</style>{body}</svg>')


def chip(x: float, y: float, label: str, fill: str, color: str, size: int = 14, dot: str | None = None) -> tuple[str, float]:
    """A pill chip. Returns its markup and its width."""
    pad, h = 14, 30
    dot_w = 16 if dot else 0
    w = text_width(label, size) + 2 * pad + dot_w
    parts = [f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{h}" rx="{h / 2}" fill="{fill}"/>']
    if dot:
        parts.append(f'<circle cx="{x + pad + 4:.1f}" cy="{y + h / 2}" r="5" fill="{dot}"/>')
    parts.append(f'<text x="{x + pad + dot_w:.1f}" y="{y + 20}" font-size="{size}" fill="{color}">{escape(label)}</text>')
    return "".join(parts), w


# ---------------------------------------------------------------- panels ----
def hero(m: Metrics, t: Theme) -> str:
    w, h = WIDTH, 280
    p, te, g = t.tones[0], t.tones[1], t.tones[2]
    out = [f'<clipPath id="card"><rect width="{w}" height="{h}" rx="40"/></clipPath>',
           f'<rect width="{w}" height="{h}" rx="40" fill="{t.surface}"/>',
           '<g clip-path="url(#card)">',
           spinning(770, 140, 128, 12, 0.05, p.bg),
           spinning(650, 236, 52, 4, 0.2, te.bg, "rev"),
           spinning(636, 58, 34, 8, 0.07, g.bg, "fast"),
           '</g>',
           f'<text x="770" y="162" text-anchor="middle" font-size="62" font-weight="500" fill="{p.fg}">PV</text>']
    handle, _ = chip(48, 40, f"@{m.login}", t.tones[4].bg, t.tones[4].fg)
    out.append(handle)
    out.append(f'<text x="46" y="136" font-size="54" font-weight="500" letter-spacing="-0.5" fill="{t.on_surface}">Prithvi Vinay</text>')
    out.append(f'<text x="48" y="174" font-size="19" fill="{t.on_variant}">{escape(TAGLINE)}</text>')
    x = 48.0
    for i, r in enumerate(m.top[:3]):
        tone = t.tones[i % 4]
        label = wrap(r.name, HERO_CHIP_MAX - 28, 14, 1)[0]
        if x + text_width(label, 14) + 28 > HERO_TEXT_LIMIT:
            break  # never run into the shapes on the right
        mark, cw = chip(x, 206, label, tone.bg, tone.fg)
        out.append(mark)
        x += cw + 10
    return svg(w, h, "".join(out), f"Prithvi Vinay. {TAGLINE}")


def stats(m: Metrics, t: Theme) -> str:
    w, h, gap = WIDTH, 172, 16
    tiles = [("Stars earned", "on original repos", m.stars), ("Contributions", "in the past year", m.contributions),
             ("Public repos", "on GitHub", m.public_repos), ("Followers", "on GitHub", m.followers)]
    tw = (w - gap * (len(tiles) - 1)) / len(tiles)
    shapes = [(12, 0.06), (4, 0.2), (8, 0.08), (6, 0.12)]
    out = []
    for i, (label, sub, value) in enumerate(tiles):
        x, tone = i * (tw + gap), t.tones[[0, 1, 2, 3][i]]
        lobes, depth = shapes[i]
        out.append(f'<rect x="{x:.1f}" y="0" width="{tw:.1f}" height="{h}" rx="32" fill="{tone.bg}"/>')
        out.append(spinning(x + tw - 38, 38, 18, lobes, depth, tone.fg, "rev" if i % 2 else ""))
        out.append(f'<text x="{x + 24:.1f}" y="96" font-size="42" font-weight="500" letter-spacing="-1" fill="{tone.fg}">{fmt(value)}</text>')
        out.append(f'<text x="{x + 24:.1f}" y="128" font-size="16" font-weight="500" fill="{tone.fg}">{escape(label)}</text>')
        out.append(f'<text x="{x + 24:.1f}" y="150" font-size="13" fill="{tone.fg}" opacity=".72">{escape(sub)}</text>')
    summary = ", ".join(f"{label}: {fmt(v)}" for label, _, v in tiles)
    return svg(w, h, "".join(out), summary)


def _blurb(r: Repo) -> str:
    if r.description:
        return r.description
    if r.homepage:
        return "Live at " + r.homepage.split("://", 1)[-1].rstrip("/")
    return ""


def repo_card(r: Repo, index: int, t: Theme) -> str:
    w, h = 432, 184  # the SVG is CARD_GAP taller, so stacked rows of cards do not touch
    tone = t.tones[index % 4]
    lobes, depth = [(12, 0.06), (4, 0.2), (8, 0.08), (6, 0.12)][index % 4]
    out = [f'<clipPath id="c"><rect width="{w}" height="{h}" rx="32"/></clipPath>',
           f'<rect width="{w}" height="{h}" rx="32" fill="{tone.bg}"/>',
           f'<g clip-path="url(#c)" opacity=".14">{spinning(w - 30, 30, 62, lobes, depth, tone.fg, "rev" if index % 2 else "")}</g>',
           f'<text x="28" y="50" font-size="21" font-weight="500" fill="{tone.fg}">{escape(wrap(r.name, CARD_TEXT, 21, 1)[0])}</text>']
    for i, line in enumerate(wrap(_blurb(r), CARD_TEXT, 15, 2)):
        out.append(f'<text x="28" y="{84 + i * 22}" font-size="15" fill="{tone.fg}" opacity=".8">{escape(line)}</text>')
    x = 28.0
    chips = []
    if r.language:
        chips.append((r.language, r.language_color or "#8e8e93"))
    chips.append((f"★ {fmt(r.stars)}", None))
    chips.append((f"{fmt(r.forks)} fork{'' if r.forks == 1 else 's'}", None))
    for label, dot in chips:
        mark, cw = chip(x, 134, label, t.chip, tone.fg, dot=dot)
        out.append(mark)
        x += cw + 8
    return svg(w, h + CARD_GAP, "".join(out), f"{r.name}: {fmt(r.stars)} stars, {fmt(r.forks)} forks. {_blurb(r)}")


def languages(m: Metrics, t: Theme) -> str:
    w, pad, row_h = WIDTH, 32, 28
    cols = LEGEND_COLUMNS
    col_w = (w - 2 * pad) / cols
    rows = max(1, math.ceil(len(m.languages) / cols))
    h = 92 + rows * row_h + 12
    out = [f'<rect width="{w}" height="{h}" rx="32" fill="{t.surface}"/>',
           f'<text x="{pad}" y="44" font-size="14" fill="{t.on_variant}">Share of code across original public repos</text>']
    bar_w, gap, x = w - 2 * pad, 4, float(pad)
    usable = bar_w - gap * (len(m.languages) - 1)
    for lang in m.languages:
        seg = max(8.0, usable * lang.share)
        out.append(f'<rect x="{x:.1f}" y="60" width="{seg:.1f}" height="18" rx="9" fill="{lang.color}"/>')
        x += seg + gap
    for i, lang in enumerate(m.languages):
        row, col = divmod(i, cols)
        x, y = pad + col * col_w, 112 + row * row_h
        out.append(f'<circle cx="{x + 5:.1f}" cy="{y - 5}" r="5" fill="{lang.color}"/>')
        out.append(f'<text x="{x + 16:.1f}" y="{y}" font-size="14" fill="{t.on_surface}">{escape(lang.name)}</text>')
        out.append(f'<text x="{x + col_w - 24:.1f}" y="{y}" text-anchor="end" font-size="14" fill="{t.on_variant}">'
                   f'{lang.share * 100:.1f}%</text>')
    summary = ", ".join(f"{l.name} {l.share * 100:.1f}%" for l in m.languages)
    return svg(w, h, "".join(out), f"Languages: {summary}")


def calendar(m: Metrics, t: Theme, today: dt.date) -> str:
    w, h = WIDTH, 262
    cell, step = 12, 15.5
    days = m.days[-371:]
    out = [f'<rect width="{w}" height="{h}" rx="32" fill="{t.surface}"/>',
           f'<text x="32" y="48" font-size="18" font-weight="500" fill="{t.on_surface}">{fmt(m.contributions)} contributions in the past year</text>']
    facts = f"{fmt(m.active_days)} active days  ·  best streak {fmt(m.longest_streak)} days"
    if m.best_day[0]:
        facts += f"  ·  best day {fmt(m.best_day[0])} on {nice_date(m.best_day[1])}"
    out.append(f'<text x="32" y="74" font-size="14" fill="{t.on_variant}" xml:space="preserve">{escape(facts)}</text>')
    if days:
        lead = (dt.date.fromisoformat(days[0].date).weekday() + 1) % 7  # Sunday-first rows
        cols = (lead + len(days) + 6) // 7
        x0 = (w - (cols - 1) * step - cell) / 2
        for i, d in enumerate(days):
            col, row = divmod(i + lead, 7)
            out.append(f'<rect x="{x0 + col * step:.1f}" y="{96 + row * step:.1f}" width="{cell}" height="{cell}" '
                       f'rx="6" fill="{t.heat[d.level]}"/>')
    out.append(f'<text x="32" y="236" font-size="12" fill="{t.on_variant}">Synced {today.day} {today:%b %Y} from the GitHub API</text>')
    lx = w - 32 - 5 * 16 - 36
    out.append(f'<text x="{lx - 8}" y="236" text-anchor="end" font-size="12" fill="{t.on_variant}">Less</text>')
    for i, c in enumerate(t.heat):
        out.append(f'<rect x="{lx + i * 16}" y="226" width="12" height="12" rx="6" fill="{c}"/>')
    out.append(f'<text x="{lx + 5 * 16 + 4}" y="236" font-size="12" fill="{t.on_variant}">More</text>')
    return svg(w, h, "".join(out), f"{fmt(m.contributions)} contributions in the past year. {facts}")


def render_all(m: Metrics, today: dt.date) -> dict[str, str]:
    files: dict[str, str] = {}
    for t in THEMES:
        files[f"hero{t.suffix}.svg"] = hero(m, t)
        files[f"stats{t.suffix}.svg"] = stats(m, t)
        files[f"languages{t.suffix}.svg"] = languages(m, t)
        files[f"calendar{t.suffix}.svg"] = calendar(m, t, today)
        for i, r in enumerate(m.top, 1):
            files[f"repo-{i}{t.suffix}.svg"] = repo_card(r, i - 1, t)
    return files
