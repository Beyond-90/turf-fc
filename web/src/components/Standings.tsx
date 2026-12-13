import type { StandingRow, Team } from "../domain/types";
import { Crest } from "./Crest";
import { FormDots } from "./ui";

export function Standings({ rows, teams, qualify = 2 }: { rows: StandingRow[]; teams: Map<string, Team>; qualify?: number }) {
  return (
    <>
      <div className="card" style={{ padding: ".4rem .6rem" }}>
        <table className="tbl">
          <thead><tr><th>#</th><th className="l">Team</th><th>P</th><th>W</th><th>D</th><th>L</th><th className="hide-sm">GF</th><th className="hide-sm">GA</th><th>GD</th><th>Pts</th><th className="hide-sm">Form</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.team_id} className={r.rank <= qualify ? "q" : ""}>
              <td>{r.rank}</td>
              <td className="l"><div className="tm"><Crest team={teams.get(r.team_id)} size={24} /><span>{r.team_name}</span>{r.unresolved && <span className="pill warn" title="Tied: needs admin tie-break">tie</span>}</div></td>
              <td>{r.P}</td><td>{r.W}</td><td>{r.D}</td><td>{r.L}</td><td className="hide-sm">{r.GF}</td><td className="hide-sm">{r.GA}</td>
              <td>{r.GD > 0 ? `+${r.GD}` : r.GD}</td><td className="pts">{r.Pts}</td><td className="hide-sm"><FormDots form={r.form} /></td>
            </tr>))}</tbody>
        </table>
      </div>
      <div className="muted" style={{ fontSize: ".7rem", margin: "-.2rem .2rem .4rem" }}>Top 2 (lime edge) qualify for the final. Ranking: Pts → GD → GF → head-to-head → admin-confirmed tie-break. The final never affects the table.</div>
    </>);
}
