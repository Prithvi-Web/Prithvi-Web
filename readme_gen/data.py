"""Fetches the profile's public GitHub data and turns it into the numbers the README shows."""
from __future__ import annotations

import datetime as dt
import json
import urllib.request
from dataclasses import dataclass

TOP_REPO_COUNT = 4
LANGUAGE_COUNT = 6
MIN_LANGUAGE_SHARE = 0.01  # smaller languages are folded into "Other"
API_TIMEOUT_S = 30

# privacy: PUBLIC limits the repos to public ones. The contribution calendar follows the token,
# so the workflow uses the built-in GITHUB_TOKEN, which sees what any visitor sees.
QUERY = """
query($login: String!) {
  user(login: $login) {
    login name bio
    followers { totalCount }
    publicRepos: repositories(ownerAffiliations: OWNER, privacy: PUBLIC) { totalCount }
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC, first: 100,
                 orderBy: {field: STARGAZERS, direction: DESC}) {
      nodes {
        name description url homepageUrl stargazerCount forkCount isFork isArchived pushedAt
        primaryLanguage { name color }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
  }
}
"""


@dataclass(frozen=True)
class Repo:
    name: str
    description: str | None
    url: str
    homepage: str | None
    stars: int
    forks: int
    language: str | None
    language_color: str | None


@dataclass(frozen=True)
class Language:
    name: str
    share: float
    color: str


@dataclass(frozen=True)
class Day:
    date: str
    count: int
    level: int  # 0-4, GitHub's own quartile shading


@dataclass(frozen=True)
class Metrics:
    login: str
    stars: int
    forks: int
    public_repos: int
    original_repos: int
    followers: int
    contributions: int
    active_days: int
    longest_streak: int
    best_day: tuple[int, str]
    top: tuple[Repo, ...]
    languages: tuple[Language, ...]
    days: tuple[Day, ...]


LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}


def fetch(login: str, token: str) -> dict:
    if not token:
        raise SystemExit("GH_TOKEN is not set: the GraphQL API needs a token (the workflow's GITHUB_TOKEN works).")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-readme-generator"},
    )
    with urllib.request.urlopen(req, timeout=API_TIMEOUT_S) as resp:
        body = json.load(resp)
    user = (body.get("data") or {}).get("user")
    if body.get("errors") or not user:
        raise SystemExit(f"GitHub API error: {body.get('errors') or 'user not found'}")
    return user


def _repo(node: dict) -> Repo:
    lang = node.get("primaryLanguage") or {}
    return Repo(
        name=node["name"], description=(node.get("description") or "").strip() or None,
        url=node["url"], homepage=(node.get("homepageUrl") or "").strip() or None,
        stars=node["stargazerCount"], forks=node["forkCount"],
        language=lang.get("name"), language_color=lang.get("color"),
    )


def _languages(nodes: list[dict]) -> tuple[Language, ...]:
    sizes: dict[str, int] = {}
    colors: dict[str, str] = {}
    for node in nodes:
        for edge in node["languages"]["edges"]:
            name = edge["node"]["name"]
            sizes[name] = sizes.get(name, 0) + edge["size"]
            colors[name] = edge["node"].get("color") or "#8e8e93"
    total = sum(sizes.values())
    if not total:
        return ()
    ranked = sorted(sizes.items(), key=lambda kv: (-kv[1], kv[0]))
    shown = [(n, s) for n, s in ranked[:LANGUAGE_COUNT] if s / total >= MIN_LANGUAGE_SHARE]
    rest = total - sum(size for _, size in shown)
    langs = [Language(name, size / total, colors[name]) for name, size in shown]
    if rest:
        langs.append(Language("Other", rest / total, "#48484a"))
    return tuple(langs)


def _days(calendar: dict, today: dt.date) -> tuple[Day, ...]:
    cutoff = today.isoformat()
    days = [Day(d["date"], d["contributionCount"], LEVELS.get(d.get("contributionLevel"), 0))
            for w in calendar["weeks"] for d in w["contributionDays"] if d["date"] <= cutoff]
    return tuple(sorted(days, key=lambda d: d.date))


def _longest_streak(days: tuple[Day, ...]) -> int:
    longest = run = 0
    for day in days:
        run = run + 1 if day.count else 0
        longest = max(longest, run)
    return longest


def compute(user: dict, profile_repo: str, today: dt.date) -> Metrics:
    """profile_repo is the README repo's name; it is left out of the top repositories."""
    nodes = user["repositories"]["nodes"]
    if user["publicRepos"]["totalCount"] > len(nodes):
        raise SystemExit(f"Only {len(nodes)} of {user['publicRepos']['totalCount']} public repos were fetched; "
                         "add pagination before trusting the totals.")
    originals = [n for n in nodes if not n["isFork"]]
    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = _days(calendar, today)
    best = max(days, key=lambda d: (d.count, d.date)) if days else Day("", 0, 0)
    ranked = sorted((n for n in originals if n["name"].lower() != profile_repo.lower()),
                    key=lambda n: (-n["stargazerCount"], n["name"].lower()))
    return Metrics(
        login=user["login"],
        stars=sum(n["stargazerCount"] for n in originals),
        forks=sum(n["forkCount"] for n in originals),
        public_repos=user["publicRepos"]["totalCount"],
        original_repos=len(originals),
        followers=user["followers"]["totalCount"],
        contributions=calendar["totalContributions"],
        active_days=sum(1 for d in days if d.count),
        longest_streak=_longest_streak(days),
        best_day=(best.count, best.date),
        top=tuple(_repo(n) for n in ranked[:TOP_REPO_COUNT]),
        languages=_languages(originals),
        days=days,
    )
