"""CSV / Excel exports built from the same Dataset the app displays."""
from __future__ import annotations

import io

import pandas as pd

from .statistics import Dataset, player_totals, session_summary
from .timeutil import fmt_date


def sessions_df(ds: Dataset) -> pd.DataFrame:
    rows = []
    for sid, s in ds.sessions.items():
        sm = session_summary(ds, sid)
        rows.append({"session": s["name"], "date": s["session_date"], "venue": s["venue"], "status": s["status"],
                     "champion": ds.teams[sm["champion_id"]]["team_name"] if sm["champion_id"] else "",
                     "runner_up": ds.teams[sm["runner_up_id"]]["team_name"] if sm["runner_up_id"] else "",
                     "final_score": sm["final_score"] or "", "matches_played": sm["matches_played"], "goals": sm["goals"],
                     "top_scorer": " / ".join(sm["top_scorer"]["players"]), "top_assists": " / ".join(sm["top_assist"]["players"])})
    return pd.DataFrame(rows)


def matches_df(ds: Dataset) -> pd.DataFrame:
    tn = lambda i: ds.teams[i]["team_name"] if i in ds.teams else ""  # noqa: E731
    return pd.DataFrame([{"session": ds.sessions[m["session_id"]]["name"], "date": ds.sessions[m["session_id"]]["session_date"],
                          "match_number": m["match_number"], "stage": m["match_stage"], "home": tn(m["home_team_id"]), "away": tn(m["away_team_id"]),
                          "home_score": m["home_score"], "away_score": m["away_score"], "home_pens": m["home_penalty_score"],
                          "away_pens": m["away_penalty_score"], "status": m["status"], "winner": tn(m["winner_team_id"]),
                          "scheduled_start": m["scheduled_start"]}
                         for m in sorted(ds.matches.values(), key=lambda m: (ds.sessions[m["session_id"]]["session_date"], m["match_number"]))])


def player_stats_df(ds: Dataset) -> pd.DataFrame:
    rows = []
    for s in ds.stats:
        m = ds.matches[s["match_id"]]
        rows.append({"session": ds.sessions[m["session_id"]]["name"], "match_number": m["match_number"], "stage": m["match_stage"],
                     "match_status": m["status"], "player": ds.players[s["player_id"]]["name"], "team": ds.teams[s["team_id"]]["team_name"],
                     "appeared": s["appeared"], "goals": s["goals"], "assists": s["assists"], "yellow_cards": s["yellow_cards"],
                     "red_cards": s["red_cards"], "dismissed": s["dismissed"], "clean_sheet": s["clean_sheet"]})
    return pd.DataFrame(rows)


def career_df(ds: Dataset) -> pd.DataFrame:
    tot = player_totals(ds)
    return pd.DataFrame([{"player": ds.players[p]["name"], **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in t.items()}} for p, t in tot.items()]
                        ).sort_values(["goals", "assists"], ascending=False)


def auction_df(ds: Dataset) -> pd.DataFrame:
    return pd.DataFrame([{"session": ds.sessions[q["session_id"]]["name"], "date": ds.sessions[q["session_id"]]["session_date"],
                          "team": ds.teams[q["team_id"]]["team_name"], "player": ds.players[q["player_id"]]["name"],
                          "auction_price": q["auction_price"], "position": q.get("assigned_position"), "captain": q["is_captain"]}
                         for q in ds.squads])


EXPORTS = {"Session results": sessions_df, "Match results": matches_df, "Player match statistics": player_stats_df,
           "Career leaderboard": career_df, "Auction results": auction_df}


def to_csv(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def to_excel(ds: Dataset) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, fn in EXPORTS.items():
            fn(ds).to_excel(xw, sheet_name=name[:31], index=False)
    return buf.getvalue()
