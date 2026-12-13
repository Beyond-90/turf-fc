from __future__ import annotations

from .team_crest import crest
from .ui import esc, form_dots, render


def standings_html(rows: list[dict], teams: dict, qualify: int = 2) -> str:
    head = ('<tr><th>#</th><th class="l">Team</th><th>P</th><th>W</th><th>D</th><th>L</th><th class="hide-sm">GF</th>'
            '<th class="hide-sm">GA</th><th>GD</th><th>Pts</th><th class="hide-sm">Form</th></tr>')
    body = []
    for r in rows:
        t = teams.get(r["team_id"])
        gd = f"+{r['GD']}" if r["GD"] > 0 else str(r["GD"])
        warn = ' <span class="pill warn" title="Tied: needs admin tie-break">tie</span>' if r["unresolved"] else ""
        body.append(f'<tr class="{"q" if r["rank"] <= qualify else ""}"><td>{r["rank"]}</td>'
                    f'<td class="l"><div class="tm">{crest(t, 24)}<span>{esc(r["team_name"])}</span>{warn}</div></td>'
                    f'<td>{r["P"]}</td><td>{r["W"]}</td><td>{r["D"]}</td><td>{r["L"]}</td><td class="hide-sm">{r["GF"]}</td>'
                    f'<td class="hide-sm">{r["GA"]}</td><td>{gd}</td><td class="pts">{r["Pts"]}</td>'
                    f'<td class="hide-sm">{form_dots(r["form"])}</td></tr>')
    return f'<div class="card" style="padding:.4rem .6rem"><table class="tbl">{head}{"".join(body)}</table></div>'


def standings(rows, teams, qualify=2) -> None:
    render(standings_html(rows, teams, qualify))
    render('<div class="muted" style="font-size:.7rem;margin:-.2rem .2rem .4rem">Top 2 (lime edge) qualify for the final. '
           'Ranking: Pts → GD → GF → head-to-head → admin-confirmed tie-break. The final never affects the table.</div>')
