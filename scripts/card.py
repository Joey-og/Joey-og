#!/usr/bin/env python3
"""Build card.svg from Joey's public GitHub data.

Standard library only, so the GitHub Action has nothing to install.
Reads public data through the REST and GraphQL APIs with the workflow's own
GITHUB_TOKEN, and writes a static SVG (no script, no external fonts, no
external images - the avatar is embedded as a data URI) so it renders as a
plain <img> in a README.

Usage:  GITHUB_TOKEN=... python3 scripts/card.py [--out card.svg]
"""

import base64
import json
import os
import sys
import urllib.error
import urllib.request

LOGIN = "Joey-og"
API = "https://api.github.com"
DISPLAY_NAME = "Joey"
TAGLINE = "a chill guy turning coffee into commits"
HANDLE = "@" + LOGIN
CREDIT = "github.com/" + LOGIN
MAX_REPOS = 3

# Palette taken from the approved card design.
NAVY = "#0A1668"
ACCENT = "#93A6FF"
CHIP_INK = "#C6D0FF"
INK = "#F2F5FF"
MUTED = "#B9C3DB"

FONT = ("Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, "
        "Arial, sans-serif")


def api(path, token, method="GET", body=None):
    req = urllib.request.Request(
        API + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "User-Agent": LOGIN + "-card-generator",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def fetch_bytes(url):
    req = urllib.request.Request(url, headers={"User-Agent": LOGIN + "-card-generator"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read(), resp.headers.get("Content-Type", "")


def esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def num(n):
    return f"{n:,}"


def trim(text, limit):
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(",.;:") + "..."


def contributions(token):
    """Last-year totals and current streak, or None when unavailable."""
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          totalCommitContributions
          contributionCalendar {
            totalContributions
            weeks { contributionDays { date contributionCount } }
          }
        }
      }
    }"""
    try:
        data = api("/graphql", token, method="POST",
                   body={"query": query, "variables": {"login": LOGIN}})
        coll = data["data"]["user"]["contributionsCollection"]
        cal = coll["contributionCalendar"]
        days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    except (urllib.error.URLError, KeyError, TypeError, ValueError) as exc:
        print(f"contributions unavailable: {exc}", file=sys.stderr)
        return None

    streak = 0
    for day in reversed(days):
        if day.get("contributionCount", 0) > 0:
            streak += 1
        else:
            break
    return {
        "total": cal.get("totalContributions"),
        "commits": coll.get("totalCommitContributions"),
        "streak": streak,
    }


def gather(token):
    user = api(f"/users/{LOGIN}", token)
    repos = api(f"/users/{LOGIN}/repos?per_page=100&type=owner&sort=updated", token)

    stars = 0
    languages = {}
    for repo in repos:
        stars += repo.get("stargazers_count", 0)
        try:
            langs = api(f"/repos/{LOGIN}/{repo['name']}/languages", token)
        except urllib.error.URLError:
            continue
        for name, size in langs.items():
            languages[name] = languages.get(name, 0) + int(size)

    top_langs = [name for name, _ in sorted(languages.items(),
                                            key=lambda kv: (-kv[1], kv[0]))][:4]

    # Top repositories by stars, then most recently pushed. The profile repo
    # itself is skipped: the card lives inside it.
    ranked = sorted(
        (r for r in repos if r["name"].lower() != LOGIN.lower()),
        key=lambda r: (r.get("stargazers_count", 0), r.get("pushed_at") or ""),
        reverse=True,
    )
    top_repos = ranked[:MAX_REPOS]

    avatar_url = user.get("avatar_url") or ""
    avatar = None
    if avatar_url:
        try:
            raw, ctype = fetch_bytes(avatar_url + ("&" if "?" in avatar_url else "?") + "s=460")
            mime = "image/png" if ctype.startswith("image/png") or raw[:8].startswith(b"\x89PNG") else "image/jpeg"
            avatar = "data:%s;base64,%s" % (mime, base64.b64encode(raw).decode("ascii"))
        except urllib.error.URLError as exc:
            print(f"avatar unavailable: {exc}", file=sys.stderr)

    return {
        "name": user.get("name") or user.get("login") or DISPLAY_NAME,
        "login": user.get("login") or LOGIN,
        "repos": user.get("public_repos"),
        "followers": user.get("followers"),
        "stars": stars,
        "languages": top_langs,
        "top_repos": top_repos,
        "avatar": avatar,
        "activity": contributions(token),
    }


def chip_width(label):
    return 52 + int(len(label) * 19 * 0.60)


def build(d):
    W, H = 1200, 840
    out = []
    a = out.append

    a(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
      f'viewBox="0 0 {W} {H}" role="img" '
      f'aria-label="{esc(d["name"])} (@{esc(d["login"])}) on GitHub">')
    a("<title>%s (@%s) on GitHub</title>" % (esc(d["name"]), esc(d["login"])))
    a("<defs>")
    a('<radialGradient id="stage" cx="48%" cy="50%" r="62%">'
      f'<stop offset="0%" stop-color="#121C60" stop-opacity="0.38"/>'
      '<stop offset="74%" stop-color="#04050A" stop-opacity="0"/>'
      '</radialGradient>')
    a('<radialGradient id="glowL" cx="9%" cy="44%" r="76%">'
      '<stop offset="0%" stop-color="#4866F6" stop-opacity="0.34"/>'
      '<stop offset="40%" stop-color="#182896" stop-opacity="0.20"/>'
      '<stop offset="72%" stop-color="#080A16" stop-opacity="0"/>'
      '</radialGradient>')
    a('<radialGradient id="glowR" cx="94%" cy="6%" r="62%">'
      '<stop offset="0%" stop-color="#3C54DC" stop-opacity="0.13"/>'
      '<stop offset="70%" stop-color="#080A16" stop-opacity="0"/>'
      '</radialGradient>')
    a('<linearGradient id="cardFill" x1="0" y1="0" x2="1" y2="1">'
      f'<stop offset="0%" stop-color="#0A0C18"/>'
      '<stop offset="48%" stop-color="#07080F"/>'
      '<stop offset="100%" stop-color="#05060C"/>'
      '</linearGradient>')
    a('<filter id="blur" x="-40%" y="-40%" width="180%" height="180%">'
      '<feGaussianBlur stdDeviation="16"/></filter>')
    a('<clipPath id="avatarClip"><circle cx="150" cy="218" r="76"/></clipPath>')
    a("</defs>")

    # Stage
    a(f'<rect width="{W}" height="{H}" fill="#04050A"/>')
    a(f'<rect width="{W}" height="{H}" fill="url(#stage)"/>')

    # Card
    a(f'<rect x="24" y="24" width="{W - 48}" height="572" rx="34" '
      'fill="url(#cardFill)" stroke="#93A6FF" stroke-opacity="0.22"/>')
    a(f'<rect x="24" y="24" width="{W - 48}" height="572" rx="34" '
      'fill="url(#glowL)"/>')
    a(f'<rect x="24" y="24" width="{W - 48}" height="572" rx="34" '
      'fill="url(#glowR)"/>')

    # Arc between the name and the star count
    a('<path d="M 236 118 C 430 44 760 36 1030 104" fill="none" '
      'stroke="#93A6FF" stroke-opacity="0.30" stroke-width="1.5"/>')

    # Avatar
    if d["avatar"]:
        a('<g>')
        a('<circle cx="150" cy="218" r="86" fill="none" stroke="#93A6FF" '
          'stroke-opacity="0.07" stroke-width="10"/>')
        a('<image x="74" y="142" width="152" height="152" '
          f'clip-path="url(#avatarClip)" preserveAspectRatio="xMidYMid slice" '
          f'href="{d["avatar"]}" xlink:href="{d["avatar"]}" '
          'xmlns:xlink="http://www.w3.org/1999/xlink"/>')
        a('<circle cx="150" cy="218" r="76" fill="none" stroke="#93A6FF" '
          'stroke-opacity="0.55" stroke-width="2"/>')
        a('</g>')

    # Identity
    a(f'<text x="254" y="152" font-family="{FONT}" font-size="21" font-weight="600" '
      f'letter-spacing="1" fill="{ACCENT}" fill-opacity="0.92">{esc(HANDLE)}</text>')
    name = d["name"]
    a(f'<text x="250" y="248" font-family="{FONT}" font-size="112" font-weight="800" '
      f'letter-spacing="-3.4" fill="{ACCENT}" fill-opacity="0.55" '
      f'filter="url(#blur)">{esc(name)}</text>')
    a(f'<text x="250" y="248" font-family="{FONT}" font-size="112" font-weight="800" '
      f'letter-spacing="-3.4" fill="{ACCENT}">{esc(name)}</text>')
    a(f'<text x="254" y="298" font-family="{FONT}" font-size="21" font-weight="500" '
      f'fill="{MUTED}">{esc(TAGLINE)}</text>')

    # Stars
    if d["stars"] is not None:
        a(f'<text x="1128" y="234" text-anchor="end" font-family="{FONT}" '
          f'font-size="96" font-weight="800" letter-spacing="-1" fill="{ACCENT}" '
          f'fill-opacity="0.55" filter="url(#blur)">{num(d["stars"])}</text>')
        a(f'<text x="1128" y="234" text-anchor="end" font-family="{FONT}" '
          f'font-size="96" font-weight="800" letter-spacing="-1" fill="{ACCENT}">'
          f'{num(d["stars"])}</text>')
        a(f'<text x="1128" y="268" text-anchor="end" font-family="{FONT}" '
          f'font-size="13" font-weight="600" letter-spacing="3.4" fill="{ACCENT}" '
          f'fill-opacity="0.78">TOTAL STARS</text>')

    # Language chips
    x = 84
    for lang in d["languages"]:
        w = chip_width(lang)
        a(f'<rect x="{x}" y="372" width="{w}" height="50" rx="25" '
          'fill="#93A6FF" fill-opacity="0.06" stroke="#93A6FF" stroke-opacity="0.42" '
          'stroke-width="1.5"/>')
        a(f'<text x="{x + w // 2}" y="404" text-anchor="middle" font-family="{FONT}" '
          f'font-size="19" font-weight="600" fill="{CHIP_INK}">{esc(lang)}</text>')
        x += w + 14

    # Contribution activity
    # Only the calendar total is used: commit counts and streaks are reported
    # differently depending on who is asking (the workflow's bot token cannot
    # see private work), and a card must not print a number it cannot stand by.
    act = d["activity"]
    if act and act.get("total") is not None:
        a(f'<text x="84" y="474" font-family="{FONT}" font-size="17" font-weight="500" '
          f'fill="{MUTED}" fill-opacity="0.72">'
          f'{num(act["total"])} contributions in the last year</text>')

    # Footer
    if d["repos"] is not None:
        foot = f'{num(d["repos"])} public repositories'
        if (d["followers"] or 0) > 0:
            foot += f'  ·  {num(d["followers"])} followers'
        a(f'<text x="84" y="552" font-family="{FONT}" font-size="17" font-weight="500" '
          f'fill="{MUTED}" fill-opacity="0.55">{esc(foot)}</text>')
    a(f'<text x="1128" y="552" text-anchor="end" font-family="{FONT}" font-size="17" '
      f'font-weight="500" letter-spacing="0.4" fill="{ACCENT}" fill-opacity="0.62">'
      f'{esc(CREDIT)}</text>')

    # Top repositories
    if d["top_repos"]:
        a(f'<text x="84" y="650" font-family="{FONT}" font-size="12" font-weight="600" '
          f'letter-spacing="3.2" fill="{ACCENT}" fill-opacity="0.55">TOP REPOSITORIES</text>')
        y = 694
        for repo in d["top_repos"]:
            name = repo["name"]
            a(f'<text x="84" y="{y}" font-family="{FONT}" font-size="18" font-weight="600" '
              f'fill="{INK}">{esc(trim(name, 26))}</text>')
            tag = "fork" if repo.get("fork") else ""
            if tag:
                a(f'<text x="84" y="{y + 18}" font-family="{FONT}" font-size="11" '
                  f'font-weight="500" letter-spacing="0.8" fill="{MUTED}" '
                  f'fill-opacity="0.45">{tag}</text>')
            desc = repo.get("description")
            if desc:
                a(f'<text x="330" y="{y}" font-family="{FONT}" font-size="16" '
                  f'font-weight="400" fill="{MUTED}" fill-opacity="0.78">'
                  f'{esc(trim(desc, 92))}</text>')
            if repo.get("stargazers_count"):
                a(f'<text x="1128" y="{y}" text-anchor="end" font-family="{FONT}" '
                  f'font-size="15" font-weight="500" fill="{ACCENT}" fill-opacity="0.7">'
                  f'{num(repo["stargazers_count"])} stars</text>')
            y += 48

    a("</svg>")
    return "\n".join(out) + "\n"


def main():
    out_path = "card.svg"
    args = sys.argv[1:]
    if "--out" in args:
        out_path = args[args.index("--out") + 1]

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN is not set")

    svg = build(gather(token))
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(svg)
    print(f"wrote {out_path} ({len(svg.encode())} bytes)")


if __name__ == "__main__":
    main()
