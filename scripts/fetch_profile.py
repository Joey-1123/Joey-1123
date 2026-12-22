#!/usr/bin/env python3
"""
Fetch live GitHub profile + repository data and write data/profile.json.

Drives the auto-updated parts of the README cards:
  - hero name, tagline (from GitHub bio), site (from blog), role (kept editable)
  - BUILD tile = public non-fork repos, SHIP tile = public repos
  - featured repo cards: description, language and star count

Runs daily before render_readme_cards.py in update-profile-art.yml. Uses
GITHUB_TOKEN / GH_TOKEN when available (higher rate limit), otherwise
unauthenticated public API calls.
"""
import datetime
import json
import os
import sys

import requests

OWNER = "Joey-1123"
# Repos shown in the three cards at the bottom of the README, in order.
FEATURED = ["memoratum", "Kiln", "impact_engine"]
DEFAULT_ROLE = "BACKEND & AI ENGINEER"

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data", "profile.json")


def session():
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    headers = {"User-Agent": "profile-readme-bot/1.0", "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    s = requests.Session()
    s.headers.update(headers)
    return s


def get_json(s, url):
    r = s.get(url, timeout=30)
    if not r.ok:
        raise RuntimeError(f"GET {url} -> {r.status_code} {r.text[:200]}")
    return r.json()


def wrap(text, n):
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > n:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return lines + [line] if line else lines


def split_name(full_name, fallback):
    # "Shubham Panchal (Joey)" -> "Shubham", "Panchal"
    clean = full_name.split("(")[0].strip()
    parts = clean.split()
    if not parts:
        return fallback, ""
    return parts[0], " ".join(parts[1:])


def site_from_blog(blog, fallback):
    url = (blog or "").strip()
    if not url:
        return fallback
    url = url.split("://", 1)[-1] if "://" in url else url
    return url.rstrip("/") or fallback


def clean(text):
    """Normalise smart punctuation so the subset fonts don't drop glyphs."""
    return (
        (text or "")
        .replace("\u2018", "'").replace("\u2019", "'")
        .replace("\u201c", '"').replace("\u201d", '"')
        .replace("\u2013", "-").replace("\u2014", "-")
        .replace("\u00a0", " ")
    )


def previous_role():
    try:
        with open(OUT, encoding="utf-8") as f:
            role = json.load(f).get("hero", {}).get("role")
            if role:
                return role
    except Exception:
        pass
    return DEFAULT_ROLE


def main():
    s = session()
    user = get_json(s, f"https://api.github.com/users/{OWNER}")
    repos = []
    for page in range(1, 10):
        batch = get_json(
            s,
            f"https://api.github.com/users/{OWNER}/repos?per_page=100&type=owner&page={page}",
        )
        repos.extend(batch)
        if len(batch) < 100:
            break
    if not repos:
        print("no repositories returned", file=sys.stderr)
        sys.exit(1)

    by_name = {r["name"]: r for r in repos}
    featured = []
    for name in FEATURED:
        r = by_name.get(name)
        if r is None:
            r = get_json(s, f"https://api.github.com/repos/{OWNER}/{name}")
        featured.append({
            "name": clean(r["name"]),
            "description": clean(r.get("description") or "").strip(),
            "language": clean(r.get("language") or "Code"),
            "stars": int(r.get("stargazers_count") or 0),
            "url": r.get("html_url") or f"https://github.com/{OWNER}/{name}",
        })

    full_name = clean(user.get("name") or OWNER)
    hello, last = split_name(full_name, OWNER)
    bio = clean((user.get("bio") or "").strip()) or "Backend and AI engineering for production systems, automation, and developer tools."
    blog = user.get("blog") or ""
    public_repos = int(user.get("public_repos") or len(repos))
    build_count = sum(1 for r in repos if not r.get("fork"))

    data = {
        "username": OWNER,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "profile": {
            "name": full_name,
            "bio": bio,
            "blog": blog,
            "company": user.get("company") or "",
            "location": user.get("location") or "",
            "followers": int(user.get("followers") or 0),
            "public_repos": public_repos,
        },
        "hero": {
            "hello": hello,
            "name": last,
            "role": previous_role(),
            "tagline": wrap(bio, 42)[:2],
            "site": site_from_blog(blog, "github.com/" + OWNER),
        },
        "build_count": build_count,
        "ship_count": public_repos,
        "repos": featured,
    }

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print(
        f"wrote {OUT}: build {build_count}, ship {public_repos}, "
        f"featured {', '.join(r['name'] for r in featured)}"
    )


if __name__ == "__main__":
    main()
