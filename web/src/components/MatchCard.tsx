import { useEffect, useState } from "react";
import type { Match, Team } from "../domain/types";
import { fmtTime, parseTs } from "../domain/time";
import { isPlayed, STATUS_LABELS } from "../domain/tournament";
import { Crest } from "./Crest";
import { Pill } from "./ui";

/** Elapsed time from PERSISTED timestamps, so the clock is identical on every device. */
export function matchClock(m: Match, halfMinutes: number, now = Date.now()): string | null {
  if (m.status === "half_time") return "HT";
  if (m.status !== "live") return null;
  const start = parseTs(m.actual_start), second = parseTs(m.second_half_start);
  let secs: number;
  if (second) secs = halfMinutes * 60 + (now - second.getTime()) / 1000;
  else if (start) secs = (now - start.getTime()) / 1000;
  else return null;
  secs = Math.max(secs, 0);
  return `${Math.floor(secs / 60)}:${String(Math.floor(secs % 60)).padStart(2, "0")}`;
}

export function useNow(active: boolean, every = 1000) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => { if (!active) return; const h = setInterval(() => setNow(Date.now()), every); return () => clearInterval(h); }, [active, every]);
  return now;
}

const PILL: Record<string, string> = { live: "live", half_time: "ht", full_time: "ft", scheduled: "", cancelled: "" };

export function MatchCard({ m, teams, sessionTeamIds, half }: { m: Match; teams: Map<string, Team>; sessionTeamIds: string[]; half: number }) {
  const home = m.home_team_id ? teams.get(m.home_team_id) : null, away = m.away_team_id ? teams.get(m.away_team_id) : null;
  const now = useNow(m.status === "live");
  const clock = matchClock(m, half, now);
  const label = STATUS_LABELS[m.status] + (clock && m.status === "live" ? ` · ${clock}` : "");
  const has = m.home_score != null, done = isPlayed(m);
  const hs = m.home_score ?? 0, as = m.away_score ?? 0;
  const resting = m.match_stage === "league" && sessionTeamIds.length === 3
    ? sessionTeamIds.filter((t) => t !== m.home_team_id && t !== m.away_team_id).map((t) => teams.get(t)?.team_name).filter(Boolean)[0] : null;
  const Block = ({ t, ph }: { t?: Team | null; ph: string }) => <div className="team"><Crest team={t} size={46} /><div className="tn">{t ? t.team_name : ph}</div></div>;
  return (
    <div className={`mc ${m.status === "live" ? "live" : ""}`}>
      <div className="top"><span>#{m.match_number} · {m.match_stage === "final" ? "Final" : "League"} · {fmtTime(m.scheduled_start)}</span><Pill kind={PILL[m.status]}>{label}</Pill></div>
      <div className="row" style={{ display: "grid" }}>
        <Block t={home} ph="Rank 1" />
        {has ? (
          <div className="score">
            <span style={done && hs > as ? { color: "var(--lime)" } : undefined}><span className="pop" key={`h${hs}`}>{hs}</span></span><span className="d">–</span>
            <span style={done && as > hs ? { color: "var(--lime)" } : undefined}><span className="pop" key={`a${as}`}>{as}</span></span>
          </div>
        ) : <div className="score vs">{m.status === "cancelled" ? "—" : fmtTime(m.scheduled_start)}</div>}
        <Block t={away} ph="Rank 2" />
      </div>
      {m.home_penalty_score != null && <div className="pens">Penalties {m.home_penalty_score}–{m.away_penalty_score} (not counted as goals)</div>}
      {resting && <div className="rest">Resting: {resting}</div>}
    </div>);
}
