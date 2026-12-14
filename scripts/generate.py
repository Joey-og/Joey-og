#!/usr/bin/env python3
"""Generate Joey's Seal Ink Monograph profile SVGs from his public GitHub data.

The look comes from the GitSkins `seal-ink-scroll` theme (MIT, (c) 2026
Furina-he): warm Xuan paper for light mode, obsidian inkstone for dark mode,
double-hairline scroll frame, cinnabar corner fretwork, a carved cinnabar seal
and a layered ink-mountain horizon.

Standard library only, so the GitHub Action has nothing to install. Every
number and string on the cards is read from the GitHub API at run time through
the workflow's own token. Nothing is hand-written per render.

Usage:  GITHUB_TOKEN=... python3 scripts/generate.py
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

LOGIN = "Joey-og"
API = "https://api.github.com"
OUT_DIR = Path(__file__).resolve().parent.parent / "assets"
README = Path(__file__).resolve().parent.parent / "README.md"

# Joey's own words from his commit "Add the card HTML source".
MOTTO = "a chill guy turning coffee into commits"
EYEBROW = "DESKTOP \u00b7 ANDROID \u00b7 LOCAL-FIRST TOOLS"

FONT_MONO = "'JetBrains Mono','SFMono-Regular',Consolas,'Liberation Mono',Menlo,monospace"
FONT_SANS = "'Inter',-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
FONT_SERIF = "'Newsreader',Georgia,'Times New Roman',serif"

PALETTES = {
    "light": {
        "bg": "#F7F3EA",
        "surface": "#FCF9F2",
        "ink": "#1C1917",
        "sub": "#4E4740",
        "muted": "#847B70",
        "border": "#2B2622",
        "borderSoft": "#DED5C5",
        "accent": "#C4362C",
        "accentFg": "#FCF9F2",
        "secondary": "#2C5E5A",
        "tertiary": "#7C5C3B",
        "highlight": "#B5842A",
        "patternBg": "#EFE8DA",
        "patternFg": "#DCD2BF",
    },
    "dark": {
        "bg": "#141311",
        "surface": "#1B1916",
        "ink": "#F2ECE1",
        "sub": "#C2B9AA",
        "muted": "#8C8274",
        "border": "#D6CCB9",
        "borderSoft": "#35312A",
        "accent": "#E0564A",
        "accentFg": "#141311",
        "secondary": "#56A39B",
        "tertiary": "#C79C6D",
        "highlight": "#DFB35B",
        "patternBg": "#221F1B",
        "patternFg": "#322E28",
    },
}


# --------------------------------------------------------------------------- #
# GitHub data
# --------------------------------------------------------------------------- #

def api(path: str, token: str, method: str = "GET", body=None):
    req = urllib.request.Request(
        API + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/vnd.github+json",
            "User-Agent": LOGIN + "-seal-ink",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def contributions(token: str):
    """Total contributions in the last year, or None when unavailable."""
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection { contributionCalendar { totalContributions } }
      }
    }"""
    try:
        data = api("/graphql", token, method="POST",
                   body={"query": query, "variables": {"login": LOGIN}})
        return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"]
    except (urllib.error.URLError, KeyError, TypeError, ValueError) as exc:
        print(f"contributions unavailable: {exc}", file=sys.stderr)
        return None


def wrap(text: str, width: int, lines: int = 2) -> list[str]:
    """Greedy word wrap to at most `lines` lines of about `width` characters."""
    words = " ".join(str(text).split()).split(" ")
    out, cur = [], ""
    for word in words:
        candidate = (cur + " " + word).strip()
        if len(candidate) <= width or not cur:
            cur = candidate
        else:
            out.append(cur)
            cur = word
        if len(out) == lines:
            break
    if len(out) < lines and cur:
        out.append(cur)
    out = out[:lines]
    joined = " ".join(out)
    if len(joined) < len(" ".join(words)):
        out[-1] = out[-1].rstrip(",.;:") + "\u2026"
    return out + [""] * (lines - len(out))


def gather(token: str) -> dict:
    user = api(f"/users/{LOGIN}", token)
    repos = api(f"/users/{LOGIN}/repos?per_page=100&sort=pushed", token)

    languages: dict[str, int] = {}
    for repo in repos:
        try:
            for name, size in api(f"/repos/{LOGIN}/{repo['name']}/languages", token).items():
                languages[name] = languages.get(name, 0) + int(size)
        except urllib.error.URLError:
            continue
    ranked_langs = [n for n, _ in sorted(languages.items(), key=lambda kv: (-kv[1], kv[0]))]

    # Featured folios: repos that carry a description, most recently pushed
    # first. The profile repo itself is skipped - the card lives inside it.
    featured = sorted(
        (r for r in repos
         if r["name"].lower() != LOGIN.lower() and (r.get("description") or "").strip()),
        key=lambda r: r.get("pushed_at") or "",
        reverse=True,
    )[:4]

    # GitHub leaves `language` empty on some repos; fall back to the biggest
    # language by bytes so a folio never prints a bare dash.
    for repo in featured:
        if not repo.get("language"):
            try:
                langs = api(f"/repos/{LOGIN}/{repo['name']}/languages", token)
                if langs:
                    repo["language"] = max(langs.items(), key=lambda kv: kv[1])[0]
            except urllib.error.URLError:
                pass

    return {
        "name": user.get("name") or LOGIN,
        "login": user.get("login") or LOGIN,
        "repos": user.get("public_repos") or 0,
        "since": (user.get("created_at") or "")[:10],
        "languages": ranked_langs,
        "contributions": contributions(token),
        "featured": featured,
    }


# --------------------------------------------------------------------------- #
# Seal Ink primitives
# --------------------------------------------------------------------------- #

def esc(text: str) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;"))


def scroll_frame(w: int, h: int, p: dict[str, str], fill_key: str = "bg") -> str:
    """Double-hairline bookbinding border with geometric corner fret brackets."""
    m, c = 8, 12
    return (
        f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" fill="{p[fill_key]}" stroke="{p["borderSoft"]}" stroke-width="1"/>'
        f'<rect x="{m}.5" y="{m}.5" width="{w - m * 2 - 1}" height="{h - m * 2 - 1}" fill="none" stroke="{p["border"]}" stroke-opacity="0.72" stroke-width="0.9"/>'
        f'<path d="M {m + 4} {m + c} L {m + 4} {m + 4} L {m + c} {m + 4}" fill="none" stroke="{p["accent"]}" stroke-width="1.3"/>'
        f'<path d="M {w - m - c} {m + 4} L {w - m - 4} {m + 4} L {w - m - 4} {m + c}" fill="none" stroke="{p["accent"]}" stroke-width="1.3"/>'
        f'<path d="M {m + 4} {h - m - c} L {m + 4} {h - m - 4} L {m + c} {h - m - 4}" fill="none" stroke="{p["accent"]}" stroke-width="1.3"/>'
        f'<path d="M {w - m - c} {h - m - 4} L {w - m - 4} {h - m - 4} L {w - m - 4} {h - m - c}" fill="none" stroke="{p["accent"]}" stroke-width="1.3"/>'
    )


def carved_seal(x: int, y: int, size: int, p: dict[str, str]) -> str:
    """Personalised cinnabar square seal, carved as a geometric 'J' monogram.

    Font-independent vector strokes only, so it renders the same everywhere.
    """
    inner = size - 8
    fg = p["accentFg"]
    sx = x + size * 0.64          # stem x
    top = y + 12
    bottom = y + size - 13
    return (
        f'<g aria-hidden="true">'
        f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="2" fill="{p["accent"]}"/>'
        f'<rect x="{x + 4}" y="{y + 4}" width="{inner}" height="{inner}" fill="none" stroke="{fg}" stroke-width="1.2"/>'
        # carved "J": stem, hook, and a light guide rule down the left gutter
        f'<path d="M {sx:.1f} {top} V {bottom - 5} Q {sx:.1f} {bottom} {sx - 5:.1f} {bottom} H {x + 15} '
        f'" fill="none" stroke="{fg}" stroke-width="2.9" stroke-linecap="square"/>'
        f'<line x1="{x + 13.5:.1f}" y1="{top + 2}" x2="{x + 13.5:.1f}" y2="{bottom - 8}" stroke="{fg}" stroke-width="0.9" stroke-opacity="0.6"/>'
        f"</g>"
    )


# --------------------------------------------------------------------------- #
# Modules
# --------------------------------------------------------------------------- #

def build_hero(p: dict[str, str], d: dict) -> str:
    w, h = 846, 300
    uid = "ink"
    seal = carved_seal(756, 62, 46, p)
    total = d["contributions"]
    langs = d["languages"]
    since = d["since"]
    since_human = ""
    if since:
        try:
            year, month, day = since.split("-")
            months = ["January", "February", "March", "April", "May", "June", "July",
                      "August", "September", "October", "November", "December"]
            since_human = f"{months[int(month) - 1]} {int(day)}, {year}"
        except (ValueError, IndexError):
            since_human = since
    metrics = [
        (p["accent"], f"{d['repos']:02d}", "PUBLIC REPOS", "Owned & forked"),
        (p["secondary"], f"{total:,}" if total is not None else "\u2014", "CONTRIBUTIONS", "Last 12 months"),
        (p["tertiary"], f"{len(langs):02d}", "LANGUAGES", "Across public repos"),
        (p["highlight"], (since_human.split()[-1] if since_human else "\u2014"), "ON GITHUB SINCE", since_human),
    ]
    cols = [22, 224, 426, 628]
    colophon = []
    for idx, (col, val, lbl, sub) in enumerate(metrics):
        cx = cols[idx]
        if idx > 0:
            colophon.append(
                f'<line x1="{cx - 10}" y1="234" x2="{cx - 10}" y2="278" stroke="{p["borderSoft"]}" stroke-width="0.9"/>'
            )
        colophon.append(
            f'<rect x="{cx}" y="234" width="5" height="5" fill="{col}"/>'
            f'<text x="{cx + 11}" y="240" font-family="{FONT_MONO}" font-size="8.5" font-weight="700" letter-spacing="0.6" fill="{p["muted"]}">{esc(lbl)}</text>'
            f'<text x="{cx}" y="263" font-family="{FONT_SERIF}" font-size="18" font-weight="700" fill="{p["ink"]}">{esc(val)}</text>'
            f'<text x="{cx}" y="280" font-family="{FONT_SANS}" font-size="10" fill="{p["sub"]}">{esc(sub)}</text>'
        )
    stack = "LANGUAGES \u00b7 " + " \u00b7 ".join(langs[:4]) if langs else "LANGUAGES \u00b7 \u2014"
    handle = "@" + d["login"].upper()

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(d['name'])} \u2014 Seal Ink Monograph GitHub profile">
  <title>{esc(d['name'])} \u2014 Seal Ink Monograph</title>
  <style>
    @keyframes mist_{uid} {{ 0%, 100% {{ transform: translateX(0px); opacity: 0.45; }} 50% {{ transform: translateX(10px); opacity: 0.72; }} }}
    .mist-{uid} {{ animation: mist_{uid} 7s ease-in-out infinite; }}
    @media (prefers-reduced-motion: reduce) {{ .mist-{uid} {{ animation: none !important; }} }}
  </style>
  {scroll_frame(w, h, p, "bg")}
  <!-- Layered geometric ink-wash mountain horizon -->
  <path d="M 480 222 Q 555 152 628 192 T 764 148 L 836 186 L 836 222 Z" fill="{p["patternBg"]}" fill-opacity="0.85"/>
  <path d="M 556 222 Q 625 168 696 198 T 836 172 L 836 222 Z" fill="{p["patternFg"]}" fill-opacity="0.58"/>
  <g class="mist-{uid}">
    <line x1="566" y1="184" x2="668" y2="184" stroke="{p["surface"]}" stroke-width="2" stroke-linecap="round"/>
    <line x1="636" y1="196" x2="724" y2="196" stroke="{p["surface"]}" stroke-width="1.6" stroke-linecap="round"/>
  </g>

  <!-- Masthead -->
  <text x="28" y="34" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="1.4" fill="{p["muted"]}">MONOGRAPH SCROLL \u00b7 {esc(handle)}</text>
  <text x="{w - 28}" y="34" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="1.1" fill="{p["muted"]}">GITHUB.COM/{esc(d['login'].upper())} \u00b7 {esc((d['since'] or '')[:4])}</text>
  <line x1="22" y1="44.5" x2="{w - 22}" y2="44.5" stroke="{p["borderSoft"]}" stroke-width="0.9"/>

  <!-- Identity -->
  <rect x="28" y="64" width="6" height="6" fill="{p["accent"]}"/>
  <text x="42" y="71" font-family="{FONT_MONO}" font-size="9.8" font-weight="700" letter-spacing="1.2" fill="{p["accent"]}">{esc(EYEBROW)}</text>
  <text x="28" y="128" font-family="{FONT_SERIF}" font-size="46" font-weight="700" fill="{p["ink"]}">{esc(d['name'])}<tspan fill="{p["accent"]}">.</tspan></text>
  <text x="28" y="160" font-family="{FONT_SERIF}" font-size="15.5" font-style="italic" fill="{p["sub"]}">{esc(MOTTO)}</text>
  <text x="28" y="190" font-family="{FONT_MONO}" font-size="10.5" fill="{p["muted"]}">{esc(stack)}</text>

  <!-- Carved cinnabar seal & vertical bookbinding rule -->
  <line x1="736.5" y1="62" x2="736.5" y2="148" stroke="{p["borderSoft"]}" stroke-width="1"/>
  {seal}
  <text x="779" y="124" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.5" letter-spacing="1" fill="{p["accent"]}">SEAL \u00b7 JOEY</text>

  <!-- Colophon rail -->
  <line x1="22" y1="222.5" x2="{w - 22}" y2="222.5" stroke="{p["border"]}" stroke-opacity="0.65" stroke-width="0.9"/>
  <line x1="22" y1="225.5" x2="{w - 22}" y2="225.5" stroke="{p["borderSoft"]}" stroke-width="0.7"/>
  {"".join(colophon)}
</svg>"""


def build_button(label: str, primary: bool, p: dict[str, str]) -> str:
    w, h = max(124, int(len(label) * 7.0) + 32), 30
    bg = p["accent"] if primary else p["surface"]
    fg = p["accentFg"] if primary else p["ink"]
    dot = p["accentFg"] if primary else p["accent"]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(label)}">
  <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" fill="{bg}" stroke="{p["border"] if primary else p["borderSoft"]}" stroke-width="1"/>
  <rect x="10" y="12" width="5" height="5" fill="{dot}"/>
  <text x="22" y="19" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" fill="{fg}">{esc(label)}</text>
</svg>"""


def build_section(code: str, title: str, right: str, p: dict[str, str]) -> str:
    w, h = 846, 36
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(code)} \u00b7 {esc(title)}">
  <rect width="{w}" height="{h}" fill="{p["bg"]}"/>
  <line x1="0" y1="2.5" x2="{w}" y2="2.5" stroke="{p["border"]}" stroke-opacity="0.75" stroke-width="1.2"/>
  <line x1="0" y1="5.5" x2="{w}" y2="5.5" stroke="{p["borderSoft"]}" stroke-width="0.7"/>
  <rect x="2" y="12" width="14" height="14" rx="1" fill="{p["accent"]}"/>
  <rect x="5" y="15" width="8" height="8" fill="none" stroke="{p["accentFg"]}" stroke-width="1"/>
  <text x="26" y="24" font-family="{FONT_SERIF}" font-size="15.5" font-weight="700" fill="{p["ink"]}">{esc(code)} \u00b7 {esc(title)}</text>
  <text x="{w - 4}" y="23" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="0.8" fill="{p["muted"]}">{esc(right)}</text>
  <line x1="0" y1="34.5" x2="{w}" y2="34.5" stroke="{p["borderSoft"]}" stroke-width="0.9"/>
</svg>"""


def build_card(idx: int, name: str, roman: str, tag: str, d1: str, d2: str,
               stack: str, p: dict[str, str]) -> str:
    w, h = 417, 196
    col = [p["accent"], p["secondary"], p["tertiary"], p["highlight"]][idx % 4]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(name)}">
  <title>{esc(name)} \u2014 Seal Ink Folio</title>
  {scroll_frame(w, h, p, "surface")}
  <rect x="9" y="9" width="{w - 18}" height="3" fill="{col}"/>
  <text x="22" y="34" font-family="{FONT_MONO}" font-size="9.2" font-weight="700" letter-spacing="1.1" fill="{col}">FOLIO {roman} \u00b7 {esc(tag)}</text>
  <rect x="{w - 38}" y="22" width="14" height="14" rx="1" fill="{col}"/>
  <rect x="{w - 35}" y="25" width="8" height="8" fill="none" stroke="{p["surface"]}" stroke-width="1"/>

  <text x="22" y="72" font-family="{FONT_SERIF}" font-size="24" font-weight="700" fill="{p["ink"]}">{esc(name)}</text>
  <text x="22" y="102" font-family="{FONT_SANS}" font-size="12.5" fill="{p["sub"]}">{esc(d1)}</text>
  <text x="22" y="122" font-family="{FONT_SANS}" font-size="12.5" fill="{p["sub"]}">{esc(d2)}</text>

  <line x1="22" y1="150" x2="{w - 22}" y2="150" stroke="{p["borderSoft"]}" stroke-width="0.9"/>
  <text x="22" y="172" font-family="{FONT_MONO}" font-size="10" fill="{p["muted"]}">{esc(stack)}</text>
  <text x="{w - 22}" y="172" text-anchor="end" font-family="{FONT_MONO}" font-size="10" font-weight="700" fill="{col}">OPEN \u2197</text>
</svg>"""


# --------------------------------------------------------------------------- #
# Assembly
# --------------------------------------------------------------------------- #

ROMANS = ["I", "II", "III", "IV"]


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def render(d: dict) -> dict[str, str]:
    files: dict[str, str] = {}
    cards = []
    for idx, repo in enumerate(d["featured"]):
        lang = repo.get("language") or ""
        status = "FORK" if repo.get("fork") else "ORIGINAL"
        tag = " \u00b7 ".join(part for part in (lang.upper() if lang else "", status) if part)
        lines = wrap(repo.get("description") or "", 52, 2)
        updated = (repo.get("pushed_at") or "")[:10]
        stack = " \u00b7 ".join(part for part in (lang, f"updated {updated}" if updated else "") if part)
        cards.append({
            "repo": repo,
            "roman": ROMANS[idx % 4],
            "tag": tag,
            "lines": lines,
            "stack": stack,
            "file": f"card-{slug(repo['name'])}",
        })
    for mode, pal in PALETTES.items():
        files[f"hero-{mode}.svg"] = build_hero(pal, d)
        files[f"sec-work-{mode}.svg"] = build_section("FOLIO I", "SELECTED WORKS", f"{len(cards):02d} MONOGRAPHS", pal)
        files[f"sec-activity-{mode}.svg"] = build_section("FOLIO II", "CONTRIBUTION LEDGER", "@" + d["login"].upper(), pal)
        files[f"btn-github-{mode}.svg"] = build_button("@" + d["login"], True, pal)
        files[f"btn-repos-{mode}.svg"] = build_button("\u00b7 Repositories", False, pal)
        for idx, card in enumerate(cards):
            files[f"{card['file']}-{mode}.svg"] = build_card(
                idx, card["repo"]["name"], card["roman"], card["tag"],
                card["lines"][0], card["lines"][1], card["stack"], pal,
            )
    return files, cards


def build_readme(d: dict, cards: list[dict]) -> str:
    def pic(light: str, dark: str, alt: str, width: str, height_attr: str) -> str:
        return (f'<picture>\n      <source media="(prefers-color-scheme: dark)" srcset="./assets/{dark}">\n'
                f'      <img src="./assets/{light}" alt="{esc(alt)}" {height_attr}="{width}">\n    </picture>')

    out = ["Hi, I'm Joey.", ""]
    out.append('<p>\n    ' + pic("hero-light.svg", "hero-dark.svg",
                                 f"{d['name']} \u2014 Seal Ink Monograph GitHub profile", "100%", "width") + "\n</p>")
    out.append("")
    out.append('<p>\n    <a href="https://github.com/' + d["login"] + '">'
               + pic("btn-github-light.svg", "btn-github-dark.svg", "@" + d["login"], "30", "height")
               + '</a>\n    <a href="https://github.com/' + d["login"] + '?tab=repositories">'
               + pic("btn-repos-light.svg", "btn-repos-dark.svg", "Repositories", "30", "height")
               + "</a>\n</p>")
    out.append("")
    out.append('<p>\n    ' + pic("sec-work-light.svg", "sec-work-dark.svg",
                                 "FOLIO I \u00b7 SELECTED WORKS", "100%", "width") + "\n</p>")
    out.append("")
    rows = [cards[i:i + 2] for i in range(0, len(cards), 2)]
    for row in rows:
        cells = []
        for card in row:
            repo = card["repo"]
            cells.append(
                f'<a href="{esc(repo["html_url"])}">'
                + pic(f"{card['file']}-light.svg", f"{card['file']}-dark.svg",
                      f"Folio {card['roman']} \u2014 {repo['name']}", "49%", "width")
                + "</a>"
            )
        out.append('<p>\n    ' + "&nbsp;".join(cells) + "\n</p>")
        out.append("")
    out.append('<p>\n    ' + pic("sec-activity-light.svg", "sec-activity-dark.svg",
                                 "FOLIO II \u00b7 CONTRIBUTION LEDGER", "100%", "width") + "\n</p>")
    out.append("")
    total = d["contributions"]
    bits = [f'{d["repos"]} public repositories']
    if total is not None:
        bits.append(f'{total:,} contributions in the last year')
    if d["languages"]:
        bits.append("languages: " + ", ".join(d["languages"][:4]))
    out.append("<sub>" + " \u00b7 ".join(bits)
               + f' \u00b7 <a href="https://github.com/{d["login"]}">github.com/{d["login"]}</a></sub>')
    out.append("")
    out.append("<!-- Generated by scripts/generate.py from live GitHub data. "
               "Theme: GitSkins seal-ink-scroll (MIT), see LICENSE-gitskins.txt. -->")
    out.append("")
    return "\n".join(out)


DEMO_STRINGS = ["Furina-he", "NeverGiveUp", "cloudlink", "openpet", "myfurina", "blessc.com"]


def validate(files: dict[str, str]) -> None:
    for name, svg in files.items():
        ET.fromstring(svg)                                  # strict XML
        assert "<script" not in svg.lower(), f"{name}: script tag"
        assert not re.search(r"\son[a-z]+\s*=", svg), f"{name}: event handler"
        assert not re.search(r'<image[^>]+href="http', svg), f"{name}: external image"
        assert "@import" not in svg, f"{name}: external font import"
        if "@keyframes" in svg:
            assert "prefers-reduced-motion" in svg, f"{name}: unguarded animation"
        for bad in DEMO_STRINGS:
            assert bad.lower() not in svg.lower(), f"{name}: demo leakage {bad}"


def main() -> None:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN is not set")

    data = gather(token)
    files, cards = render(data)
    validate(files)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("*.svg"):        # drop assets for repos that fell out
        old.unlink()
    for name, svg in files.items():
        (OUT_DIR / name).write_text(svg, encoding="utf-8")
    README.write_text(build_readme(data, cards), encoding="utf-8")
    print(f"[seal-ink] wrote {len(files)} validated SVGs + README.md "
          f"({len(cards)} folios: {', '.join(c['repo']['name'] for c in cards)})")


if __name__ == "__main__":
    main()
