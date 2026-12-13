import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Crest, Jersey } from "../components/Crest";
import { CardIcon, Icon } from "../components/Icons";
import { MatchCard } from "../components/MatchCard";
import { Standings } from "../components/Standings";
import { Banner, Empty, Pill, Section, Tabs, useWrite } from "../components/ui";
import { useAuth } from "../data/auth";
import { completedRows, sessionSummary, type Dataset, type SessionSummary } from "../domain/stats";
import { fmtDate } from "../domain/time";
import { computeStandings } from "../domain/tournament";
import { rpc } from "../lib/api";
import { Data } from "./shared";

function SessionCard({ ds, sm }: { ds: Dataset; sm: SessionSummary }) {
  const s = sm.session, champ = sm.champion_id ? ds.teams.get(sm.champion_id) : null, ts = sm.top_scorer, ta = sm.top_assist;
  return <div className="card">
    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: ".5rem" }}>
      <div><div style={{ fontFamily: "var(--head)", fontWeight: 800, fontSize: "1.35rem", textTransform: "uppercase", lineHeight: 1.05 }}>{s.name}</div>
        <div className="muted" style={{ fontSize: ".8rem" }}>{fmtDate(s.session_date)} · {s.venue || "Venue TBC"}</div></div>
      <Pill kind={s.status === "completed" ? "ft" : ""}>{s.status}</Pill></div>
    <div style={{ display: "flex", gap: ".3rem", margin: ".5rem 0" }}>{sm.teams.map((t) => <Crest key={t.id} team={t} size={28} />)}</div>
    {champ && <div style={{ display: "flex", alignItems: "center", gap: ".4rem", margin: ".4rem 0" }}><Icon kind="trophy" size={20} /><b style={{ color: "var(--gold)" }}>{champ.team_name}</b><span className="muted">{sm.final_score}</span></div>}
    <div className="muted" style={{ fontSize: ".78rem", marginBottom: ".2rem" }}>{sm.matches_played}/{sm.matches_total} matches · {sm.goals} goals</div>
    {(ts.players.length > 0 || ta.players.length > 0) && <div className="muted" style={{ fontSize: ".78rem" }}>⚽ {ts.players.join(" / ") || "—"} ({ts.value}) · 🅰️ {ta.players.join(" / ") || "—"} ({ta.value})</div>}
  </div>;
}

function Detail({ ds, sid }: { ds: Dataset; sid: string }) {
  const { isAdmin } = useAuth(), write = useWrite();
  const [tab, setTab] = useState("Squads"), [ok, setOk] = useState(false);
  const s = ds.sessions.get(sid)!, sm = sessionSummary(ds, sid), teams = new Map(sm.teams.map((t) => [t.id, t]));
  const matches = ds.sessionMatches(sid), squads = ds.sessionSquads(sid), rows = completedRows(ds, { sessionId: sid });
  const nav = useNavigate();
  const agg = new Map<string, { n: string; team?: string; apps: number; g: number; a: number; yc: number; rc: number; cs: number }>();
  for (const r of rows) {
    const x = agg.get(r.player_id) ?? { n: ds.name(r.player_id), team: r.team_name, apps: 0, g: 0, a: 0, yc: 0, rc: 0, cs: 0 };
    x.apps++; x.g += r.goals; x.a += r.assists; x.yc += r.yellow_cards; x.rc += r.red_cards; x.cs += r.clean_sheet ? 1 : 0; agg.set(r.player_id, x);
  }
  const table = matches.length ? computeStandings(sm.teams, matches) : [];
  const awards: [string, string, string][] = [];
  if (sm.champion_id) awards.push(["Champions", teams.get(sm.champion_id)!.team_name, "trophy"]);
  if (sm.top_scorer.players.length) awards.push(["Golden Boot", `${sm.top_scorer.players.join(" / ")} (${sm.top_scorer.value})`, "boot"]);
  if (sm.top_assist.players.length) awards.push(["Playmaker", `${sm.top_assist.players.join(" / ")} (${sm.top_assist.value})`, "assist"]);
  if (table.some((r) => r.P)) {
    const best = table.reduce((a, b) => (b.GF > a.GF ? b : a)), tight = table.reduce((a, b) => (b.GA < a.GA ? b : a));
    awards.push(["Best attack", `${best.team_name} (${best.GF} goals)`, "ball"], ["Best defence", `${tight.team_name} (${tight.GA} conceded)`, "glove"]);
  }
  return <div className="stack">
    <Link to="/sessions">← All sessions</Link>
    <SessionCard ds={ds} sm={sm} />
    {s.status === "completed" && <><Banner>🔒 Completed sessions are read-only.</Banner>
      {isAdmin && <><label className="check"><input type="checkbox" checked={ok} onChange={(e) => setOk(e.target.checked)} /> I want to reopen this session to correct results</label>
        <button className="btn" disabled={!ok} onClick={() => write(() => rpc("reopen_session", { p_session: sid }), "Session reopened")}>Reopen for corrections</button></>}</>}
    <Tabs tabs={["Squads", "Fixtures", "Table & final", "Players", "Cards", "Awards"]} value={tab} onChange={setTab} />
    {tab === "Squads" && sm.teams.map((t) => { const q = squads.filter((x) => x.team_id === t.id);
      return <div className="squad" key={t.id}><div className="hd"><Crest team={t} size={36} /><div className="tt">{t.team_name}</div></div>
        <div className="muted" style={{ fontSize: ".8rem", marginBottom: ".4rem" }}>Captain: {t.captain_name || "—"} · spent {q.reduce((a, x) => a + x.auction_price, 0)} / {s.auction_budget}</div>
        <div className="pgrid">{q.length ? q.map((x) => <div className="jersey" key={x.id}><Jersey team={t} size={28} /><span className="jn">{ds.name(x.player_id)}</span><span className="pr">{x.auction_price}</span></div>) : <span className="muted">No players</span>}</div></div>; })}
    {tab === "Fixtures" && (matches.length ? matches.map((m) => <div key={m.id}><MatchCard m={m} teams={teams} sessionTeamIds={sm.teams.map((t) => t.id)} half={Number(s.half_duration)} />
      <button className="btn sm" onClick={() => nav(`/matches/${m.id}`)}>Open in Match Centre</button></div>) : <div className="muted-s">No fixtures were generated for this session.</div>)}
    {tab === "Table & final" && <>{matches.length > 0 && <Standings rows={table} teams={teams} />}
      {sm.champion_id && <div className="champ"><span className="ico"><Icon kind="trophy" size={40} /></span><div className="big">{teams.get(sm.champion_id)!.team_name}</div>
        <div className="muted">Final {sm.final_score ?? ""} · Runner-up: {sm.runner_up_id ? teams.get(sm.runner_up_id)?.team_name : "—"}</div></div>}</>}
    {tab === "Players" && (agg.size ? <div className="card table-scroll"><table className="dtable"><thead><tr><th>Player</th><th>Team</th><th>Apps</th><th>G</th><th>A</th><th>YC</th><th>RC</th><th>CS</th></tr></thead>
      <tbody>{[...agg.values()].sort((a, b) => b.g - a.g || b.a - a.a).map((x) => <tr key={x.n}><td>{x.n}</td><td>{x.team}</td><td>{x.apps}</td><td>{x.g}</td><td>{x.a}</td><td>{x.yc}</td><td>{x.rc}</td><td>{x.cs}</td></tr>)}</tbody></table></div>
      : <div className="muted-s">No player statistics recorded yet.</div>)}
    {tab === "Cards" && <>{!rows.some((r) => r.yellow_cards || r.red_cards) && <div className="muted-s">No cards recorded.</div>}
      {rows.filter((r) => r.yellow_cards || r.red_cards).map((r) => <div className="ev" key={r.match_id + r.player_id}>{Array.from({ length: r.yellow_cards }, (_, i) => <CardIcon key={"y" + i} kind="yellow" />)}{Array.from({ length: r.red_cards }, (_, i) => <CardIcon key={"r" + i} kind="red" />)}
        <b>{ds.name(r.player_id)}</b><span className="muted">{r.team_name} · match #{ds.matches.get(r.match_id)?.match_number}{r.dismissed ? " (dismissed)" : ""}</span></div>)}
      <div className="muted-s">Each card belongs to its match only; nothing carries forward.</div></>}
    {tab === "Awards" && (awards.length ? <div className="grid">{awards.map(([t, v, i]) => <div className="tile" key={t}><Icon kind={i} size={26} /><div className="l">{t}</div><div style={{ fontWeight: 700, marginTop: ".2rem" }}>{v}</div></div>)}</div> : <div className="muted-s">Awards appear once results are in.</div>)}
  </div>;
}

export default function Sessions() {
  const { id } = useParams();
  const [year, setYear] = useState(""), [venue, setVenue] = useState(""), [champ, setChamp] = useState("");
  return <Data>{(ds) => {
    if (id && ds.sessions.has(id)) return <Detail ds={ds} sid={id} />;
    if (!ds.sessions.size) return <><Section title="Sessions" sub="match history" /><Empty title="No sessions yet" text="Create the first one in Admin & Settings." /></>;
    const sums = [...ds.sessions.keys()].map((sid) => sessionSummary(ds, sid));
    const years = [...new Set(sums.map((x) => ds.yearOf(x.session.id)).filter(Boolean))].sort().reverse() as number[];
    const venues = [...new Set(sums.map((x) => x.session.venue).filter(Boolean))].sort();
    const champs = [...new Set(sums.map((x) => (x.champion_id ? ds.teams.get(x.champion_id)?.team_name : null)).filter(Boolean))].sort() as string[];
    const out = sums.filter((x) => (!year || String(ds.yearOf(x.session.id)) === year) && (!venue || x.session.venue === venue)
      && (!champ || (x.champion_id && ds.teams.get(x.champion_id)?.team_name === champ)))
      .sort((a, b) => (a.session.session_date < b.session.session_date ? 1 : a.session.session_date > b.session.session_date ? -1 : a.session.created_at < b.session.created_at ? 1 : -1));
    const Sel = ({ v, set, label, opts }: { v: string; set: (s: string) => void; label: string; opts: (string | number)[] }) =>
      <select aria-label={label} value={v} onChange={(e) => set(e.target.value)}><option value="">{label}: All</option>{opts.map((o) => <option key={o}>{o}</option>)}</select>;
    return <div className="stack"><Section title="Sessions" sub="match history" />
      <div className="three"><Sel v={year} set={setYear} label="Year" opts={years} /><Sel v={venue} set={setVenue} label="Venue" opts={venues} /><Sel v={champ} set={setChamp} label="Champion" opts={champs} /></div>
      {!out.length && <div className="muted-s">No sessions match these filters.</div>}
      {out.map((sm) => <div key={sm.session.id}><SessionCard ds={ds} sm={sm} /><Link className="btn" to={`/sessions/${sm.session.id}`}>Open session</Link></div>)}
    </div>;
  }}</Data>;
}
