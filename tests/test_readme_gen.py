"""Offline tests for the README generator. Run: python -m unittest discover -s tests"""
import datetime as dt
import html
import os
import re
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from readme_gen import data, render  # noqa: E402

TODAY = dt.date(2026, 12, 21)


def repo(name, stars, forks=0, fork=False, desc="A thing.", lang=("Python", "#3572A5"), url=None, home=None):
    return {
        "name": name, "description": desc, "url": url or f"https://github.com/me/{name}",
        "homepageUrl": home, "stargazerCount": stars, "forkCount": forks, "isFork": fork,
        "isArchived": False, "pushedAt": "2026-12-01T00:00:00Z",
        "primaryLanguage": {"name": lang[0], "color": lang[1]} if lang else None,
        "languages": {"edges": [{"size": stars * 10 + 100, "node": {"name": lang[0], "color": lang[1]}}] if lang else []},
    }


def calendar(counts, end=TODAY):
    """counts: list of ints, oldest first, ending on `end`."""
    start = end - dt.timedelta(days=len(counts) - 1)
    days = []
    for i, n in enumerate(counts):
        level = "NONE" if n == 0 else "FOURTH_QUARTILE"
        days.append({"date": (start + dt.timedelta(days=i)).isoformat(), "contributionCount": n,
                     "contributionLevel": level})
    weeks = [{"contributionDays": days[i:i + 7]} for i in range(0, len(days), 7)]
    return {"totalContributions": sum(counts), "weeks": weeks}


def user(repos, counts=None, followers=65, public_repos=None):
    counts = counts if counts is not None else [0] * 360 + [1, 2, 0, 3, 4]
    return {
        "login": "me", "name": "Me Person", "bio": "Builds things.",
        "followers": {"totalCount": followers},
        "publicRepos": {"totalCount": public_repos if public_repos is not None else len(repos)},
        "repositories": {"nodes": repos},
        "contributionsCollection": {"contributionCalendar": calendar(counts)},
    }


class ComputeTests(unittest.TestCase):
    def test_stars_exclude_forks(self):
        m = data.compute(user([repo("a", 10), repo("b", 5), repo("f", 7, fork=True)]), "me", TODAY)
        self.assertEqual(m.stars, 15)

    def test_forks_received_exclude_forked_repos(self):
        m = data.compute(user([repo("a", 1, forks=3), repo("f", 0, forks=9, fork=True)]), "me", TODAY)
        self.assertEqual(m.forks, 3)

    def test_public_repo_count_matches_github_tab_including_forks(self):
        m = data.compute(user([repo("a", 1), repo("f", 0, fork=True)], public_repos=2), "me", TODAY)
        self.assertEqual(m.public_repos, 2)

    def test_top_repos_sorted_by_stars_and_skip_profile_repo_and_forks(self):
        repos = [repo("small", 1), repo("me", 50), repo("big", 99), repo("mid", 20), repo("f", 500, fork=True),
                 repo("tiny", 0), repo("x", 2)]
        m = data.compute(user(repos), "me", TODAY)
        self.assertEqual([r.name for r in m.top], ["big", "mid", "x", "small"])

    def test_top_repo_ties_break_by_name_for_stable_output(self):
        m = data.compute(user([repo("b", 2), repo("a", 2)]), "me", TODAY)
        self.assertEqual([r.name for r in m.top], ["a", "b"])

    def test_contribution_total_is_githubs_number(self):
        m = data.compute(user([repo("a", 1)], counts=[3, 0, 5]), "me", TODAY)
        self.assertEqual(m.contributions, 8)

    def test_active_days_and_best_day(self):
        m = data.compute(user([repo("a", 1)], counts=[3, 0, 9, 0]), "me", TODAY)
        self.assertEqual(m.active_days, 2)
        self.assertEqual(m.best_day, (9, (TODAY - dt.timedelta(days=1)).isoformat()))

    def test_longest_streak(self):
        m = data.compute(user([repo("a", 1)], counts=[1, 1, 0, 1, 1, 1, 0]), "me", TODAY)
        self.assertEqual(m.longest_streak, 3)

    def test_future_days_are_ignored(self):
        cal = calendar([1, 1, 5], end=TODAY + dt.timedelta(days=1))
        u = user([repo("a", 1)])
        u["contributionsCollection"]["contributionCalendar"] = cal
        m = data.compute(u, "me", TODAY)
        self.assertEqual(m.active_days, 2)

    def test_languages_share_sums_to_one_and_is_sorted(self):
        repos = [repo("a", 10, lang=("Rust", "#dea584")), repo("b", 1, lang=("Go", "#00ADD8"))]
        m = data.compute(user(repos), "me", TODAY)
        self.assertAlmostEqual(sum(l.share for l in m.languages), 1.0)
        self.assertEqual(m.languages[0].name, "Rust")

    def test_tiny_languages_fold_into_other(self):
        repos = [repo("a", 1000, lang=("Rust", "#dea584")), repo("b", 0, lang=("Go", "#00ADD8"))]
        m = data.compute(user(repos), "me", TODAY)  # Go is 100 of 10,200 bytes, under 1%
        self.assertEqual([l.name for l in m.languages], ["Rust", "Other"])

    def test_refuses_to_undercount_when_repos_were_not_all_fetched(self):
        with self.assertRaises(SystemExit):
            data.compute(user([repo("a", 1)], public_repos=101), "me", TODAY)

    def test_repo_without_language_does_not_crash(self):
        m = data.compute(user([repo("a", 3, lang=None)]), "me", TODAY)
        self.assertEqual(m.top[0].language, None)


class TextTests(unittest.TestCase):
    def test_wrap_respects_width_and_line_cap(self):
        lines = render.wrap("one two three four five six seven eight nine ten", 100, 15, 2)
        self.assertLessEqual(len(lines), 2)
        for line in lines:
            self.assertLessEqual(render.text_width(line, 15), 100)
        self.assertTrue(lines[-1].endswith("…"))

    def test_wrap_short_text_untouched(self):
        self.assertEqual(render.wrap("short", 400, 15, 2), ["short"])

    def test_wrap_breaks_a_single_overlong_word(self):
        lines = render.wrap("a" * 60, 100, 15, 2)
        self.assertTrue(all(render.text_width(l, 15) <= 100 for l in lines))

    def test_capitals_are_measured_wider_than_lowercase(self):
        self.assertGreater(render.text_width("WWWWW", 15), render.text_width("wwwww", 15) * 0.99)
        self.assertGreater(render.text_width("ABCDE", 15), render.text_width("abcde", 15))
        self.assertGreater(render.text_width("界界", 15), render.text_width("ab", 15))

    def test_long_repo_name_is_cut_with_an_ellipsis(self):
        long = data.compute(user([repo("a-really-long-repository-name-that-keeps-going", 1)]), "me", TODAY)
        svg = render.repo_card(long.top[0], 0, render.LIGHT)
        self.assertIn("…", svg)
        self.assertNotIn("keeps-going<", svg)

    def test_hero_chips_never_reach_the_shapes(self):
        names = ["Extraordinarily-Long-Repository-Name-Number-One", "Another-Very-Long-Repository-Name",
                 "Third-Repository-With-A-Long-Name"]
        m = data.compute(user([repo(n, 9 - i) for i, n in enumerate(names)]), "me", TODAY)
        svg = render.hero(m, render.LIGHT)
        for x, w in re.findall(r'<rect x="([\d.]+)" y="206" width="([\d.]+)"', svg):
            self.assertLessEqual(float(x) + float(w), render.HERO_TEXT_LIMIT)

    def test_all_caps_description_stays_in_the_card(self):
        m = data.compute(user([repo("a", 1, desc="WOW " * 40)]), "me", TODAY)
        svg = render.repo_card(m.top[0], 0, render.LIGHT)
        for x, size, body in re.findall(r'<text x="([\d.]+)" y="\d+" font-size="(\d+)"[^>]*>([^<]*)<', svg):
            self.assertLessEqual(float(x) + render.text_width(html.unescape(body), int(size)), 432 - 16)

    def test_compact_number(self):
        self.assertEqual(render.fmt(1932), "1,932")


def sample_metrics():
    repos = [repo("TreeMap-Disk-Visualizer", 1432, 96, desc="TreeMap is a fully downloadable app that can run on mac, windows, and linux & more <script>", lang=("TypeScript", "#3178c6")),
             repo("cinematic-city-blender", 492, 44, desc="A 10 second 8K film of Manhattan, built entirely with code in Blender."),
             repo("AeroNav3D", 2, 1, lang=("HTML", "#e34c26")),
             repo("TreeMap-Landing-Page", 2, desc=None, home="https://tree-map-landing-page.vercel.app")]
    return data.compute(user(repos, counts=[0, 4, 0, 316] * 91 + [1]), "me", TODAY)


class RenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = sample_metrics()
        cls.svgs = render.render_all(cls.m, TODAY)

    def test_every_panel_is_well_formed_xml(self):
        for name, svg in self.svgs.items():
            with self.subTest(name=name):
                ET.fromstring(svg)

    def test_expected_panels(self):
        names = set(self.svgs)
        self.assertTrue({"hero.svg", "stats.svg", "languages.svg", "calendar.svg"} <= names)
        self.assertEqual(len([n for n in names if n.startswith("repo-") and "-dark" not in n]), 4)

    def test_every_panel_has_a_dark_twin(self):
        for name in [n for n in self.svgs if "-dark" not in n]:
            with self.subTest(name=name):
                self.assertIn(name.replace(".svg", "-dark.svg"), self.svgs)
                self.assertNotEqual(self.svgs[name], self.svgs[name.replace(".svg", "-dark.svg")])

    def test_user_text_is_escaped(self):
        self.assertNotIn("<script>", "".join(self.svgs.values()))

    def test_stats_show_the_true_numbers(self):
        svg = self.svgs["stats.svg"]
        for value in (self.m.stars, self.m.contributions, self.m.public_repos, self.m.followers):
            self.assertIn(f">{render.fmt(value)}<", svg)

    def test_repo_cards_show_name_and_stars(self):
        for i, r in enumerate(self.m.top, 1):
            svg = self.svgs[f"repo-{i}.svg"]
            self.assertIn(r.name, svg)
            self.assertIn(render.fmt(r.stars), svg)

    def test_nothing_starts_hidden(self):
        """GitHub may paint only an SVG's first frame. No content may begin invisible."""
        for name, svg in self.svgs.items():
            with self.subTest(name=name):
                self.assertNotRegex(svg, r'opacity="0"')
                self.assertNotRegex(svg, r"(from|0%)\s*\{[^}]*opacity:\s*0[;}]")
                self.assertNotRegex(svg, r'width="0"')

    def test_no_external_references(self):
        for name, svg in self.svgs.items():
            with self.subTest(name=name):
                self.assertNotRegex(svg, r'(href|src)="https?://')
                self.assertNotIn("@import", svg)

    def test_no_timestamp_finer_than_a_day(self):
        """A per-minute stamp would make the bot commit every hour even when nothing changed."""
        for svg in self.svgs.values():
            self.assertNotRegex(svg, r"\d{1,2}:\d{2}")

    def test_text_stays_inside_the_panel(self):
        """Left-anchored text must end before the right edge, by the same width estimate the layout uses."""
        for name, svg in self.svgs.items():
            width = float(re.search(r'width="([\d.]+)"', svg).group(1))
            for x, attrs, size, body in re.findall(r'<text x="([\d.]+)"([^>]*?)font-size="(\d+)"[^>]*>([^<]*)<', svg):
                if "text-anchor" in attrs:
                    continue
                end = float(x) + render.text_width(html.unescape(body), int(size))
                with self.subTest(name=name, text=body):
                    self.assertLessEqual(end, width - 16)

    def test_animation_respects_reduced_motion(self):
        self.assertIn("prefers-reduced-motion", self.svgs["hero.svg"])


class ReadmeTests(unittest.TestCase):
    def test_readme_images_exist(self):
        with open(os.path.join(ROOT, "README.md")) as f:
            readme = f.read()
        local = re.findall(r'(?:src|srcset)="(assets/[^"?]+)', readme)
        self.assertTrue(local)
        for path in local:
            with self.subTest(path=path):
                self.assertTrue(os.path.exists(os.path.join(ROOT, path)), path)

    def test_top_repos_block_links_each_repo_in_rank_order(self):
        from readme_gen import build
        m = sample_metrics()
        block = build.top_repos_block(m)
        urls = re.findall(r'<a href="([^"]+)">', block)
        self.assertEqual(urls, [r.url for r in m.top])
        self.assertTrue(block.startswith(build.TOP_START) and block.endswith(build.TOP_END))

    def test_top_repos_alt_text_is_escaped(self):
        from readme_gen import build
        m = data.compute(user([repo('odd"name<x>', 3)]), "me", TODAY)
        block = build.top_repos_block(m)
        self.assertIn("odd&quot;name&lt;x&gt;", block)
        self.assertNotIn('odd"name', block)

    def test_stamp_versions_tracks_content(self):
        from readme_gen import build
        stamped = build.stamp_versions('<img src="assets/hero.svg?v=deadbeef"/><img src="assets/nope.svg"/>')
        self.assertRegex(stamped, r'assets/hero\.svg\?v=[0-9a-f]{8}"')
        self.assertNotIn("deadbeef", stamped)
        self.assertIn('src="assets/nope.svg"', stamped)

    def test_readme_keeps_the_view_counter_key(self):
        """Changing the counter's username would reset the profile view count to zero."""
        with open(os.path.join(ROOT, "README.md")) as f:
            self.assertIn("komarev.com/ghpvc/?username=Prithvi-Web", f.read())


if __name__ == "__main__":
    unittest.main()
