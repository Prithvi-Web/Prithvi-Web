"""Fetch live data, write the SVG panels and refresh the README's dynamic parts.

  GH_TOKEN=... python -m readme_gen.build            live data (the workflow does this)
  python -m readme_gen.build --from FILE.json         replay a saved API response, no network
"""
from __future__ import annotations

import datetime as dt
import glob
import hashlib
import json
import os
import re
import sys
from html import escape

from . import data, render

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
README = os.path.join(ROOT, "README.md")
LOGIN = os.environ.get("GH_LOGIN", "Prithvi-Web")
PROFILE_REPO = LOGIN
TOP_START, TOP_END = "<!-- top-repos:start -->", "<!-- top-repos:end -->"
ASSET_REF = re.compile(r'(assets/[\w./-]+\.(?:svg|gif))(?:\?v=[0-9a-f]+)?')


def write_if_changed(path: str, content: str) -> bool:
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            if f.read() == content:
                return False
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return True


def picture(light: str, dark: str, alt: str, width: str) -> str:
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{dark}"/>'
            f'<img src="{light}" alt="{alt}" width="{width}"/></picture>')


def top_repos_block(m: data.Metrics) -> str:
    cells = []
    for i, r in enumerate(m.top, 1):
        alt = escape(f"{r.name}, {r.stars:,} stars")
        cells.append(f'<a href="{escape(r.url)}">{picture(f"assets/repo-{i}.svg", f"assets/repo-{i}-dark.svg", alt, "49%")}</a>')
    return TOP_START + "\n" + "\n".join(cells) + "\n" + TOP_END


def stamp_versions(readme: str) -> str:
    """Append ?v=<content hash> to each asset so GitHub's image cache can never show stale numbers."""
    def repl(match: re.Match) -> str:
        path = os.path.join(ROOT, match.group(1))
        if not os.path.exists(path):
            return match.group(1)
        with open(path, "rb") as f:
            digest = hashlib.sha1(f.read()).hexdigest()[:8]
        return f"{match.group(1)}?v={digest}"
    return ASSET_REF.sub(repl, readme)


def update_readme(m: data.Metrics) -> bool:
    with open(README, encoding="utf-8") as f:
        readme = f.read()
    pattern = re.compile(re.escape(TOP_START) + r".*?" + re.escape(TOP_END), re.S)
    if not pattern.search(readme):
        raise SystemExit(f"README.md is missing the {TOP_START} ... {TOP_END} markers")
    readme = pattern.sub(lambda _: top_repos_block(m), readme)
    return write_if_changed(README, stamp_versions(readme))


def main(argv: list[str]) -> None:
    if "--from" in argv:
        with open(argv[argv.index("--from") + 1], encoding="utf-8") as f:
            user = json.load(f)
    else:
        user = data.fetch(LOGIN, os.environ.get("GH_TOKEN", ""))
        if "--save" in argv:
            with open(argv[argv.index("--save") + 1], "w", encoding="utf-8") as f:
                json.dump(user, f)
    today = dt.datetime.now(dt.timezone.utc).date()
    m = data.compute(user, PROFILE_REPO, today)
    os.makedirs(ASSETS, exist_ok=True)
    rendered = render.render_all(m, today)
    changed = [name for name, content in rendered.items()
               if write_if_changed(os.path.join(ASSETS, name), content)]
    for path in glob.glob(os.path.join(ASSETS, "repo-*.svg")):
        if os.path.basename(path) not in rendered:  # fewer top repos than before
            os.remove(path)
            changed.append(os.path.basename(path) + " (removed)")
    if update_readme(m):
        changed.append("README.md")
    print(f"{m.stars:,} stars, {m.contributions:,} contributions, {m.public_repos} public repos, "
          f"{m.followers} followers; top: {', '.join(r.name for r in m.top)}")
    print("changed: " + (", ".join(changed) if changed else "nothing"))


if __name__ == "__main__":
    main(sys.argv[1:])
