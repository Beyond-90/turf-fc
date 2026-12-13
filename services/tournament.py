"""League standings, qualification and final logic. Pure functions over plain dicts."""
from __future__ import annotations

from collections import defaultdict

WIN_PTS, DRAW_PTS = 3, 1
STATUS_LABELS = {"scheduled": "Scheduled", "live": "Live", "half_time": "Half-time", "full_time": "Full-time",
                 "cancelled": "Cancelled"}
SESSION_STATUSES = ["draft", "upcoming", "ongoing", "completed", "cancelled"]


def is_played(m: dict) -> bool:
    """A match counts only when it is full-time with both scores recorded. Unplayed != 0-0 draw."""
    return m.get("status") == "full_time" and m.get("home_score") is not None and m.get("away_score") is not None


def match_winner(m: dict) -> str | None:
    """Winner team id. Regular-time score decides; penalties only break a drawn final. League draws -> None."""
    if not is_played(m):
        return None
    if m["home_score"] != m["away_score"]:
        return m["home_team_id"] if m["home_score"] > m["away_score"] else m["away_team_id"]
    hp, ap = m.get("home_penalty_score"), m.get("away_penalty_score")
    if m.get("match_stage") == "final" and hp is not None and ap is not None and hp != ap:
        return m["home_team_id"] if hp > ap else m["away_team_id"]
    return None


def _table(team_ids, matches):
    t = {i: {"team_id": i, "P": 0, "W": 0, "D": 0, "L": 0, "GF": 0, "GA": 0, "GD": 0, "Pts": 0, "results": []} for i in team_ids}
    for m in sorted(matches, key=lambda x: x.get("match_number", 0)):
        h, a = m["home_team_id"], m["away_team_id"]
        if h not in t or a not in t:
            continue
        hs, as_ = m["home_score"], m["away_score"]
        for tid, gf, ga in ((h, hs, as_), (a, as_, hs)):
            r = t[tid]
            r["P"] += 1
            r["GF"] += gf
            r["GA"] += ga
            r["GD"] = r["GF"] - r["GA"]
            if gf > ga:
                r["W"] += 1; r["Pts"] += WIN_PTS; r["results"].append("W")
            elif gf == ga:
                r["D"] += 1; r["Pts"] += DRAW_PTS; r["results"].append("D")
            else:
                r["L"] += 1; r["results"].append("L")
    return t


def _group_by(items, keyfn):
    """Group already-sorted items into runs of equal key (descending order preserved)."""
    groups, last = [], object()
    for it in items:
        k = keyfn(it)
        if groups and k == last:
            groups[-1].append(it)
        else:
            groups.append([it]); last = k
    return groups


def compute_standings(teams: list[dict], matches: list[dict]) -> list[dict]:
    """Rank teams: Pts, GD, GF, head-to-head, admin tie-break (teams.tiebreak_rank). Final never counts.

    Returns rows with: rank, team_id, team_name, P,W,D,L,GF,GA,GD,Pts, form, unresolved (bool), decided_by.
    Teams that remain inseparable keep display order by `sort_order` and are flagged unresolved — never alphabetical.
    """
    ordered_teams = sorted(teams, key=lambda t: (t.get("sort_order", 0), t["team_name"]))
    league = [m for m in matches if m.get("match_stage") == "league" and is_played(m)]
    table = _table([t["id"] for t in ordered_teams], league)
    info = {t["id"]: t for t in ordered_teams}
    order_idx = {t["id"]: i for i, t in enumerate(ordered_teams)}

    base_key = lambda r: (r["Pts"], r["GD"], r["GF"])  # noqa: E731
    rows = sorted(table.values(), key=lambda r: (tuple(-x for x in base_key(r)), order_idx[r["team_id"]]))
    final_rows: list[dict] = []
    for g in _group_by(rows, base_key):
        if len(g) == 1:
            g[0]["decided_by"] = "standard"; g[0]["unresolved"] = False
            final_rows += g
            continue
        ids = {r["team_id"] for r in g}
        h2h = _table(ids, [m for m in league if m["home_team_id"] in ids and m["away_team_id"] in ids])
        g.sort(key=lambda r: (tuple(-x for x in base_key(h2h[r["team_id"]])), order_idx[r["team_id"]]))
        for sub in _group_by(g, lambda r: base_key(h2h[r["team_id"]])):
            if len(sub) == 1:
                sub[0]["decided_by"] = "head_to_head"; sub[0]["unresolved"] = False
                final_rows += sub
                continue
            ranks = [info[r["team_id"]].get("tiebreak_rank") for r in sub]
            if all(x is not None for x in ranks) and len(set(ranks)) == len(ranks):
                sub.sort(key=lambda r: info[r["team_id"]]["tiebreak_rank"])
                for r in sub:
                    r["decided_by"] = "admin"; r["unresolved"] = False
            else:
                for r in sub:
                    r["decided_by"] = "tied"; r["unresolved"] = True
            final_rows += sub
    for i, r in enumerate(final_rows):
        r["rank"] = i + 1
        r["team_name"] = info[r["team_id"]]["team_name"]
        r["form"] = r.pop("results")[-5:]
    return final_rows


def league_progress(matches: list[dict]) -> dict:
    league = [m for m in matches if m.get("match_stage") == "league"]
    done = [m for m in league if is_played(m)]
    cancelled = [m for m in league if m.get("status") == "cancelled"]
    return {"total": len(league), "played": len(done), "cancelled": len(cancelled),
            "complete": bool(league) and len(done) + len(cancelled) == len(league) and len(done) > 0}


def qualification(standings: list[dict], matches: list[dict], places: int = 2) -> dict:
    """Decide the finalists. status: 'pending' | 'tie' | 'ready'."""
    prog = league_progress(matches)
    if not prog["complete"]:
        return {"status": "pending", "finalists": None, "message": f"{prog['played']}/{prog['total']} league matches played"}
    for g in _unresolved_groups(standings):
        ranks = [r["rank"] for r in g]
        if min(ranks) <= places < max(ranks):  # group straddles the qualification line
            names = ", ".join(r["team_name"] for r in g)
            return {"status": "tie", "finalists": None, "tied": [r["team_id"] for r in g],
                    "message": f"Qualification tie between {names}: an administrator must confirm the tie-break."}
    return {"status": "ready", "finalists": [r["team_id"] for r in standings[:places]],
            "message": "Finalists confirmed"}


def _unresolved_groups(standings):
    groups, cur = [], []
    for r in standings:
        if r["unresolved"] and cur and cur[-1]["Pts"] == r["Pts"] and cur[-1]["GD"] == r["GD"] and cur[-1]["GF"] == r["GF"]:
            cur.append(r)
        elif r["unresolved"]:
            if cur:
                groups.append(cur)
            cur = [r]
        else:
            if cur:
                groups.append(cur); cur = []
    if cur:
        groups.append(cur)
    return [g for g in groups if len(g) > 1]


def final_state(final: dict | None, qual: dict) -> dict:
    """What should happen to the final fixture given current qualification.

    action: 'none' | 'set' (teams empty -> can populate) | 'confirm_reset' (finalists changed after result) | 'update' (changed, unplayed)
    """
    if final is None or qual["status"] != "ready":
        return {"action": "none"}
    want = qual["finalists"]
    have = [final.get("home_team_id"), final.get("away_team_id")]
    if not any(have):
        return {"action": "set", "home": want[0], "away": want[1]}
    if set(have) == set(want):
        return {"action": "none"}
    has_result = final.get("status") != "scheduled" or final.get("home_score") is not None
    return {"action": "confirm_reset" if has_result else "update", "home": want[0], "away": want[1]}


def champion_and_runner_up(final: dict | None) -> tuple[str | None, str | None]:
    w = match_winner(final) if final else None
    if not w:
        return None, None
    runner = final["away_team_id"] if w == final["home_team_id"] else final["home_team_id"]
    return w, runner
