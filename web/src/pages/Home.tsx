import { Link, useNavigate } from "react-router-dom";
import { Crest } from "../components/Crest";
import { Icon, PITCH } from "../components/Icons";
import { MatchCard } from "../components/MatchCard";
import { Standings } from "../components/Standings";
import { Empty, Pill, Section, Tiles } from "../components/ui";
import { setting } from "../data/snapshot";
import { hallOfFame, overallStats, sessionSummary } from "../domain/stats";
import { fmtDate, fmtTime } from "../domain/time";
import { computeStandings } from "../domain/tournament";
import { Data, featuredSession } from "./shared";

export default function Home() {
  const nav = useNavigate();
  return <Data>{(ds, snap) => {
    const s = featuredSession(ds), o = overallStats(ds);
    const matches = s ? ds.sessionMatches(s.id) : [];
    const teamsList = s ? ds.sessionTeams(s.id) : [];
    const teams = new Map(teamsList.map((t) => [t.id, t]));
    const nxt = matches.find((m) => m.status === "live" || m.status === "half_time") ?? matches.find((m) => m.status === "scheduled");
    const live = matches.filter((m) => m.status === "live" || m.status === "half_time"), upcoming = matches.filter((m) => m.status === "scheduled");
    const shown = live.length || upcoming.length ? [...live.slice(0, 1), ...upcoming.slice(0, 3)] : matches.slice(-2);
    const champs = [...ds.results.values()].sort((a, b) => (a.completed_at < b.completed_at ? 1 : -1));
    const minApps = Number(setting(snap, "min_appearances", 3));
    const h = hallOfFame(ds, minApps);
    const fmt = (rows: { value: number; name: string }[], f = (v: number) => v.toFixed(0)) => rows.length ? [f(rows[0].value), rows.map((r) => r.name).join(" / ")] : ["—", ""];
    const items: [string, string, string[]][] = [["Top scorer", "boot", fmt(h.top_scorer)], ["Assist leader", "assist", fmt(h.assist_leader)], ["Most tournament wins", "trophy", fmt(h.most_wins)],
      ["Most appearances", "shirt", fmt(h.most_apps)], ["Best goals / match", "boot", fmt(h.best_gpm, (v) => v.toFixed(2))]];
    const cs = champs[0] ? sessionSummary(ds, champs[0].session_id) : null;
    const champ = champs[0] ? ds.teams.get(champs[0].champion_team_id) : null;

    return <div className="stack">
      <div className="hero">
        <div className="pitch">{PITCH}</div>
        <div className="brand">TURF <b>FC</b></div><div className="tag">Every Game. Every Goal. Every Legacy.</div>
        {s && <><div className="md">Matchday · {s.name}</div>
          <div className="meta">{fmtDate(s.session_date, true)} · {s.venue || "Venue TBC"} · kickoff {nxt?.scheduled_start ? fmtTime(nxt.scheduled_start) : s.start_time.slice(0, 5)}</div>
          <div style={{ marginBottom: ".8rem" }}><Pill kind={s.status === "ongoing" ? "ft" : ""}>{s.status}</Pill></div></>}
      </div>
      <button className="btn primary" onClick={() => nav("/matches")}>Open Match Centre →</button>

      <Section title="The numbers" sub="all completed matches" />
      <Tiles cls="g3" items={[[o.sessions, "Sessions"], [o.matches, "Matches"], [o.goals, "Goals", true], [o.players, "Players"], [o.tournaments, "Tournaments"], [o.avg_goals.toFixed(1), "Goals / match"]]} />
      {o.matches === 0 && <div className="muted" style={{ fontSize: ".78rem" }}>No matches completed yet — everything here fills in automatically as results are entered.</div>}

      {s && (matches.length ? <>
        <Section title="Current matchday" sub={s.name} />
        {shown.map((m) => <MatchCard key={m.id} m={m} teams={teams} sessionTeamIds={teamsList.map((t) => t.id)} half={Number(s.half_duration)} />)}
        {matches.some((m) => m.match_stage === "league") && <><Section title="Standings" /><Standings rows={computeStandings(teamsList, matches)} teams={teams} /></>}
      </> : <Empty title="No fixtures yet" text="An administrator can generate fixtures from Admin → Sessions." />)}

      <Section title="Latest champions" />
      {champ && cs ? (
        <div className="champ"><span className="ico"><Icon kind="trophy" size={54} /></span>
          <div className="muted" style={{ fontSize: ".72rem", textTransform: "uppercase", letterSpacing: ".1em" }}>{cs.session.name} · {fmtDate(cs.session.session_date)}</div>
          <div style={{ display: "flex", alignItems: "center", gap: ".6rem", margin: ".4rem 0" }}><Crest team={champ} size={46} /><div className="big">{champ.team_name}</div></div>
          <div className="muted">Captain: <b style={{ color: "var(--text)" }}>{champ.captain_name || "—"}</b>{cs.final_score ? ` · Final ${cs.final_score}` : ""}</div>
          <div style={{ marginTop: ".5rem", fontSize: ".85rem" }}>{ds.sessionSquads(cs.session.id).filter((q) => q.team_id === champ.id).map((q) => ds.name(q.player_id)).join(" · ") || "Squad not recorded"}</div>
        </div>) : <Empty title="No champions yet" text="The first completed tournament will crown one here." />}

      <Section title="Hall of Fame" sub={`rates need ≥ ${minApps} appearances`} />
      <div className="grid g3">{items.map(([t, ic, [v, n]]) => (
        <div className="tile" key={t}><div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}><div className="l" style={{ margin: 0 }}>{t}</div><Icon kind={ic} size={20} /></div>
          <div className="v lime num" style={{ marginTop: ".3rem" }}>{v}</div><div className="muted" style={{ fontSize: ".8rem" }}>{n}</div></div>))}</div>
      <div style={{ textAlign: "center" }}><Link to="/leaders">All leaderboards →</Link></div>
    </div>;
  }}</Data>;
}
