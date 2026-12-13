import { useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Crest } from "../components/Crest";
import { CardIcon, Icon } from "../components/Icons";
import { MatchCard } from "../components/MatchCard";
import { Standings } from "../components/Standings";
import { Banner, Empty, Panel, Section, useWrite } from "../components/ui";
import { useAuth } from "../data/auth";
import type { Dataset } from "../domain/stats";
import { timeBudget } from "../domain/fixtures";
import { championAndRunnerUp, computeStandings, finalState, leagueProgress, qualification } from "../domain/tournament";
import type { Match, Session } from "../domain/types";
import { parseTs } from "../domain/time";
import { queryClient, rpc, update } from "../lib/api";
import { MatchEntry } from "./MatchEntry";
import { Data, SessionPicker, featuredSession } from "./shared";


function FinalPanel({ ds, s, matches }: { ds: Dataset; s: Session; matches: Match[] }) {
  const { isAdmin } = useAuth(), write = useWrite();
  const [ranks, setRanks] = useState<Record<string, number>>({}), [ok, setOk] = useState(false);
  const final = matches.find((m) => m.match_stage === "final");
  if (!final) return null;
  const teamsList = ds.sessionTeams(s.id), teams = new Map(teamsList.map((t) => [t.id, t]));
  const rows = computeStandings(teamsList, matches), q = qualification(rows, matches), fs = finalState(final, q);
  const canEdit = isAdmin && s.status !== "completed";
  const [champ, runner] = championAndRunnerUp(final);
  const name = (id: string) => teams.get(id)?.team_name ?? "?";
  return <>
    {q.status === "pending" && <Banner>🏁 Final: {q.message}. The top two qualify automatically after all league matches.</Banner>}
    {q.status === "tie" && <><Banner kind="warn"><b>Tie-break needed.</b> {q.message} Nobody is chosen alphabetically.</Banner>
      {canEdit && <div className="stack"><div className="muted-s">Rank the tied teams (1 = best) to confirm the administrator decision:</div>
        <div className="three">{q.tied.map((tid) => <div className="field" key={tid}><label>{name(tid)}</label>
          <select value={ranks[tid] ?? 1} onChange={(e) => setRanks({ ...ranks, [tid]: Number(e.target.value) })}>{q.tied.map((_, i) => <option key={i}>{i + 1}</option>)}</select></div>)}</div>
        <button className="btn primary" onClick={async () => {
          const picks = q.tied.map((t) => [t, ranks[t] ?? 1] as const);
          if (new Set(picks.map((p) => p[1])).size !== picks.length) return write(async () => { throw new Error("Each tied team needs a different rank."); }, "");
          await write(() => Promise.all(picks.map(([t, r]) => update("teams", { id: t }, { tiebreak_rank: r }))), "Tie-break saved");
        }}>Confirm tie-break</button></div>}</>}
    {(fs.action === "set" || fs.action === "update") && canEdit &&
      <button className="btn primary" onClick={() => write(() => rpc("set_final_teams", { p_session: s.id, p_home: fs.home, p_away: fs.away, p_reset: false }), "Final fixture set")}>Set final: {name(fs.home)} vs {name(fs.away)}</button>}
    {fs.action === "confirm_reset" && <><Banner kind="err"><b>League results changed.</b> The finalists are now {name(fs.home)} and {name(fs.away)}, but the final already has a result. Updating the final will <b>erase its score and player stats</b> (kept in the audit log).</Banner>
      {canEdit && <><label className="check"><input type="checkbox" checked={ok} onChange={(e) => setOk(e.target.checked)} /> I understand — reset the final</label>
        <button className="btn danger" disabled={!ok} onClick={() => write(() => rpc("set_final_teams", { p_session: s.id, p_home: fs.home, p_away: fs.away, p_reset: true }), "Final reset")}>Reset final & update finalists</button></>}</>}
    {champ && runner && <div className="champ"><span className="ico"><Icon kind="trophy" size={46} /></span><div className="muted" style={{ fontSize: ".72rem", textTransform: "uppercase", letterSpacing: ".1em" }}>Champions</div>
      <div style={{ display: "flex", alignItems: "center", gap: ".6rem", marginTop: ".3rem" }}><Crest team={teams.get(champ)} size={44} /><div className="big">{name(champ)}</div></div>
      <div className="muted" style={{ marginTop: ".3rem" }}>Runner-up: {name(runner)}</div></div>}
    {champ && runner && isAdmin && !["completed", "cancelled"].includes(s.status) &&
      <button className="btn primary" onClick={() => write(() => rpc("complete_session", { p_session: s.id, p_champion: champ, p_runner_up: runner }), "Session completed")}>🏆 Complete session</button>}
  </>;
}

function MatchDetail({ ds, s, m }: { ds: Dataset; s: Session; m: Match }) {
  const { isAdmin } = useAuth(), write = useWrite();
  const [rev, setRev] = useState(0);
  const teamsList = ds.sessionTeams(s.id), teams = new Map(teamsList.map((t) => [t.id, t]));
  const stats = new Map(ds.stats.filter((x) => x.match_id === m.id).map((x) => [x.player_id, x]));
  const clock = (status: string) => write(async () => { await rpc("set_match_status", { p_match_id: m.id, p_expected_version: m.version, p_status: status }); await queryClient.refetchQueries({ queryKey: ["snapshot"] }); setRev((r) => r + 1); }, "Clock updated");
  const editable = isAdmin && s.status !== "completed" && !!m.home_team_id && !!m.away_team_id;
  const ev = (key: "goals" | "assists" | "yellow_cards" | "red_cards" | "clean_sheet") => [...stats.entries()].filter(([, x]) => x[key]).map(([pid, x]) => ({ pid, x, t: teams.get(x.team_id)! }));
  const hg = [...stats.values()].filter((x) => x.team_id === m.home_team_id).reduce((a, x) => a + x.goals, 0);
  const ag = [...stats.values()].filter((x) => x.team_id === m.away_team_id).reduce((a, x) => a + x.goals, 0);
  return <div className="stack">
    <Link to={`/matches?s=${s.id}`}>← All matches</Link>
    <MatchCard m={m} teams={teams} sessionTeamIds={teamsList.map((t) => t.id)} half={Number(s.half_duration)} />
    {editable && <>
      <h5>Match clock</h5><div className="muted-s">Timestamps are stored in the database, so the clock is correct on every device.</div>
      <div className="three">
        <button className="btn" disabled={m.status !== "scheduled"} onClick={() => clock("live")}>▶ Kick off</button>
        <button className="btn" disabled={m.status !== "live"} onClick={() => clock("half_time")}>⏸ Half-time</button>
        <button className="btn" disabled={m.status !== "half_time"} onClick={() => clock("live")}>▶ 2nd half</button></div>
      <Panel title="⚽ Enter score & player stats" open={["live", "half_time", "scheduled"].includes(m.status)}><MatchEntry key={`${m.id}-${rev}`} m={m} ds={ds} onSaved={() => setRev((r) => r + 1)} /></Panel></>}
    <Section title="Lineups" />
    <div className="two">{[m.home_team_id, m.away_team_id].map((tid, i) => {
      if (!tid) return <div key={i} className="muted-s">To be decided</div>;
      const t = teams.get(tid)!, squad = ds.sessionSquads(s.id).filter((q) => q.team_id === tid), appeared = squad.filter((q) => stats.has(q.player_id));
      return <div className="card" key={tid}><div className="row"><Crest team={t} size={28} /><b>{t.team_name}</b></div>
        {!appeared.length && <div className="muted" style={{ fontSize: ".7rem" }}>Squad (appearances not recorded)</div>}
        {(appeared.length ? appeared : squad).map((q) => <div className="ev" key={q.id}><span>{ds.name(q.player_id)}{stats.get(q.player_id)?.is_goalkeeper ? " 🧤" : ""}</span></div>)}</div>; })}</div>
    <Section title="Match events" />
    {!stats.size ? <div className="muted-s">No individual statistics recorded for this match.</div> : <>
      <div className="card">
        {ev("goals").map(({ pid, x, t }) => <div className="ev" key={"g" + pid}><Icon kind="ball" size={18} /><b>{ds.name(pid)}</b> <span className="muted">{t.team_name}</span><span style={{ marginLeft: "auto" }} className="num">×{x.goals}</span></div>)}
        {ev("assists").map(({ pid, x, t }) => <div className="ev" key={"a" + pid}><Icon kind="assist" size={18} /><b>{ds.name(pid)}</b> <span className="muted">assist · {t.team_name}</span><span style={{ marginLeft: "auto" }} className="num">×{x.assists}</span></div>)}
        {ev("yellow_cards").map(({ pid, x, t }) => <div className="ev" key={"y" + pid}><CardIcon kind="yellow" /><b>{ds.name(pid)}</b> <span className="muted">{t.team_name}</span><span style={{ marginLeft: "auto" }} className="num">×{x.yellow_cards}</span></div>)}
        {ev("red_cards").map(({ pid, x, t }) => <div className="ev" key={"r" + pid}><CardIcon kind="red" /><b>{ds.name(pid)}</b> <span className="muted">{t.team_name}</span><span style={{ marginLeft: "auto" }} className="num">×{x.red_cards}</span></div>)}
        {ev("clean_sheet").map(({ pid }) => <div className="ev" key={"c" + pid}><Icon kind="glove" size={18} /><b>{ds.name(pid)}</b> <span className="muted">clean sheet</span></div>)}
        {![...stats.values()].some((x) => x.goals || x.assists || x.yellow_cards || x.red_cards || x.clean_sheet) && <span className="muted">Nothing recorded beyond appearances.</span>}</div>
      {m.status === "full_time" && (hg < (m.home_score ?? 0) || ag < (m.away_score ?? 0)) && <div className="muted-s">Unattributed / own goals: {(m.home_score ?? 0) - hg} home, {(m.away_score ?? 0) - ag} away.</div>}
      <div className="muted-s">Cards apply to this match only — they never carry forward and cause no suspensions.</div></>}
  </div>;
}

export default function Matches() {
  const { id } = useParams();
  const [sp, setSp] = useSearchParams();
  const nav = useNavigate();
  return <Data>{(ds) => {
    const m = id ? ds.matches.get(id) : null;
    const feat = featuredSession(ds);
    const sid = m?.session_id ?? (sp.get("s") && ds.sessions.has(sp.get("s")!) ? sp.get("s")! : feat?.id ?? "");
    const s = ds.sessions.get(sid);
    if (!s) return <Empty title="No sessions yet" text="An administrator can create the first session in Admin & Settings." />;
    if (id && m) return <MatchDetail ds={ds} s={s} m={m} />;
    const matches = ds.sessionMatches(sid), teamsList = ds.sessionTeams(sid), teams = new Map(teamsList.map((t) => [t.id, t]));
    const rows = computeStandings(teamsList, matches), prog = leagueProgress(matches);
    const tb = matches.length ? timeBudget({ start: parseTs(matches[0].scheduled_start) ?? new Date(), booking: Number(s.booking_duration), half: Number(s.half_duration), halftime: Number(s.halftime_duration),
      break: Number(s.match_break_duration), buffer: Number(s.buffer_duration) }, matches.filter((x) => x.match_stage === "league").length, matches.some((x) => x.match_stage === "final")) : null;
    return <div className="stack">
      <Section title="Match Centre" />
      <SessionPicker ds={ds} value={sid} onChange={(v) => setSp({ s: v })} />
      {!matches.length ? <Empty title="No fixtures yet" text="Generate fixtures in Admin → Sessions." /> : <>
        {tb && !tb.fits && <Banner kind="warn">⏱ This format needs {tb.total} min but the booking is {tb.booking} min.</Banner>}
        {matches.map((m) => <div key={m.id}><MatchCard m={m} teams={teams} sessionTeamIds={teamsList.map((t) => t.id)} half={Number(s.half_duration)} />
          <button className="btn" style={{ marginTop: ".3rem" }} onClick={() => nav(`/matches/${m.id}`)}>Match details</button></div>)}
        <Section title="Standings" sub={`${prog.played}/${prog.total} league matches`} />
        <Standings rows={rows} teams={teams} />
        <FinalPanel ds={ds} s={s} matches={matches} />
      </>}
    </div>;
  }}</Data>;
}
