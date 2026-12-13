"""Parse a pasted team list into teams + players, matching against the existing player registry.

Accepted shape (blank line between teams; first name under a header is the captain):

    Team 1 - black
    Rongeet
    aishik
    ...
    Team 2- Red
    Dimpy
"""
from __future__ import annotations

import re
from difflib import get_close_matches

COLOURS = {  # name -> (primary, secondary)
    "black": ("#111827", "#F4F7F2"), "white": ("#F4F7F2", "#111827"), "red": ("#EF4444", "#F4F7F2"),
    "blue": ("#3B82F6", "#F4F7F2"), "green": ("#22C55E", "#F4F7F2"), "yellow": ("#FACC15", "#111827"),
    "orange": ("#F97316", "#F4F7F2"), "purple": ("#A855F7", "#F4F7F2"), "pink": ("#EC4899", "#F4F7F2"),
    "grey": ("#6B7280", "#F4F7F2"), "gray": ("#6B7280", "#F4F7F2"), "sky": ("#38BDF8", "#111827"),
    "maroon": ("#7F1D1D", "#F4F7F2"), "navy": ("#1E3A8A", "#F4F7F2"), "lime": ("#C5F43D", "#111827"),
}
FALLBACK = [("#C5F43D", "#111827"), ("#38BDF8", "#111827"), ("#F97316", "#F4F7F2"), ("#A855F7", "#F4F7F2")]
NOISE = {"gk", "goalkeeper", "keeper", "friend", "2nd", "(c)", "c"}
HEADER = re.compile(r"^\s*team\b\s*[\w]*\s*[-–—:]*\s*(.*)$", re.I)
PRICE = re.compile(r"^(?P<n>.*?[A-Za-z].*?)[\s,:\-–]*\(?(?P<p>\d{1,4})\)?\s*$")
BULLET = re.compile(r"^\s*(?:[-•*]|\d+[.)])\s+")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", s.lower())).strip()


def _core(s: str) -> str:
    return " ".join(w for w in _norm(s).split() if w not in NOISE)


def match_player(name: str, registry: list[dict]) -> dict | None:
    """Best registry match: exact -> ignoring noise words (gk, friend…) -> close spelling. None = a new player."""
    n, c = _norm(name), _core(name)
    for p in registry:
        if _norm(p["name"]) == n:
            return p
    for p in registry:
        if c and _core(p["name"]) == c:
            return p
    cores = {_core(p["name"]): p for p in registry if _core(p["name"])}
    close = get_close_matches(c, list(cores), n=1, cutoff=0.82) if c else []
    return cores[close[0]] if close else None


def parse_roster(text: str, registry: list[dict]) -> list[dict]:
    blocks: list[dict] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        h = HEADER.match(line)
        if h and not BULLET.match(line):
            blocks.append({"colour_name": h.group(1).strip().lower(), "names": []})
        elif blocks:
            blocks[-1]["names"].append(BULLET.sub("", line).strip())
    teams = []
    for i, b in enumerate(blocks):
        pc, sc = COLOURS.get(b["colour_name"].split()[0] if b["colour_name"] else "", FALLBACK[i % len(FALLBACK)])
        players, seen = [], set()
        for j, nm in enumerate(b["names"]):
            price = 0
            pm = PRICE.match(nm)
            if pm and not re.search(r"\b\d+(st|nd|rd|th)\b\s*$", nm, re.I):   # "Kundan 66" / "Kundan - 66" / "Kundan (66)"
                nm, price = pm.group("n").strip(" -–,:("), int(pm.group("p"))
            is_gk = bool(re.search(r"\b(gk|goalkeeper|keeper)\b", nm, re.I))
            m = match_player(nm, registry)
            clean = m["name"] if m else " ".join(w for w in nm.split() if w.lower().strip("()") not in {"gk", "goalkeeper", "keeper"}).strip().title()
            key = (m["id"] if m else clean.lower())
            if not clean or key in seen:
                continue
            seen.add(key)
            players.append({"input": nm, "name": clean, "player_id": m["id"] if m else None, "matched": bool(m),
                            "position": "GK" if is_gk else (m.get("preferred_position") if m else None), "is_captain": j == 0, "price": price})
        if not players:
            continue
        cap = players[0]["name"]
        teams.append({"colour_name": b["colour_name"], "primary_colour": pc, "secondary_colour": sc,
                      "team_name": f"Team {cap}", "captain_name": cap, "captain_is_playing": True, "players": players})
    return teams


def roster_problems(teams: list[dict]) -> list[str]:
    errs, seen = [], {}
    if len(teams) < 2:
        errs.append("Found fewer than two teams. Start each team with a line like “Team 1 - black”.")
    names = [t["team_name"].lower() for t in teams]
    if len(set(names)) != len(names):
        errs.append("Two teams ended up with the same name.")
    for t in teams:
        for p in t["players"]:
            k = p["player_id"] or p["name"].lower()
            if k in seen and seen[k] != t["team_name"]:
                errs.append(f"{p['name']} is listed in both {seen[k]} and {t['team_name']}.")
            seen[k] = t["team_name"]
    return errs
