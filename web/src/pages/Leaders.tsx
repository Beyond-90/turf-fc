import { useState } from "react";
import { Icon } from "../components/Icons";
import { Empty, Section, Tabs } from "../components/ui";
import { setting } from "../data/snapshot";
import { LEADERBOARDS, leaderboard, playerTotals, podium, type Ranked } from "../domain/stats";
import { fmtDate } from "../domain/time";
import { Data, sortedSessions } from "./shared";

const FMT = { int: (v: number) => v.toFixed(0), "2dp": (v: number) => v.toFixed(2), "1dp": (v: number) => v.toFixed(1), pct: (v: number) => `${v.toFixed(0)}%` };

function Podium({ rows, f }: { rows: Ranked[]; f: (v: number) => string }) {
  const top = podium(rows);
  if (!top.length) return null;
  let shown = top.length <= 3 ? top.slice(0, 3) : top.slice(0, 6);
  if (top.length === 3 && top.map((r) => r.rank).join() === "1,2,3") shown = [top[1], top[0], top[2]];
  return <div className="podium" style={{ gridTemplateColumns: `repeat(${Math.min(shown.length, 3)},1fr)` }}>{shown.map((r) =>
    <div key={r.player_id} className={`pod r${r.rank}`}><div className="medal">{r.rank}</div><div className="nm">{r.name}</div><div className="val">{f(r.value)}</div></div>)}</div>;
}

export default function Leaders() {
  const [scope, setScope] = useState("All time"), [sid, setSid] = useState(""), [year, setYear] = useState(""), [team, setTeam] = useState("");
  const [minApps, setMin] = useState<number | null>(null), [tab, setTab] = useState("Leaderboards"), [open, setOpen] = useState<string>("golden_boot");
  return <Data>{(ds, snap) => {
    const min = minApps ?? Number(setting(snap, "min_appearances", 3));
    const sessions = sortedSessions(ds, true);
    const years = [...new Set(sessions.map((s) => ds.yearOf(s.id)).filter(Boolean))] as number[];
    const teamNames = [...new Set([...ds.teams.values()].map((t) => t.team_name))].sort();
    const filter = scope === "Session" ? { sessionId: sid || sessions[0]?.id } : scope === "Calendar year" ? { year: Number(year || years[0]) } : scope === "Team" ? { teamName: team || teamNames[0] } : {};
    const totals = playerTotals(ds, filter);
    const hof = leaderboard(ds, "tournament_wins", playerTotals(ds));
    return <div className="stack">
      <Section title="Leaderboards" sub="ties are shared, never random" />
      <div className="two">
        <select aria-label="Period" value={scope} onChange={(e) => setScope(e.target.value)}>{["All time", "Session", "Calendar year", "Team"].map((x) => <option key={x}>{x}</option>)}</select>
        {scope === "Session" && <select aria-label="Session" value={sid || sessions[0]?.id} onChange={(e) => setSid(e.target.value)}>{sessions.map((s) => <option key={s.id} value={s.id}>{s.name} · {fmtDate(s.session_date)}</option>)}</select>}
        {scope === "Calendar year" && <select aria-label="Year" value={year || years[0]} onChange={(e) => setYear(e.target.value)}>{years.map((y) => <option key={y}>{y}</option>)}</select>}
        {scope === "Team" && <select aria-label="Team" value={team || teamNames[0]} onChange={(e) => setTeam(e.target.value)}>{teamNames.map((t) => <option key={t}>{t}</option>)}</select>}
      </div>
      <div className="field"><label>Minimum appearances for rate-based boards</label><input type="number" min={0} max={50} value={min} onChange={(e) => setMin(Number(e.target.value))} /></div>
      <Tabs tabs={["Leaderboards", "Hall of Fame"]} value={tab} onChange={setTab} />
      {tab === "Leaderboards" ? <>
        {![...totals.values()].some((t) => t.appearances) && <Empty title="No stats yet" text="Leaderboards fill automatically from completed matches." />}
        {LEADERBOARDS.map((lb) => {
          const rows = leaderboard(ds, lb.key, totals, min, lb.rate), f = FMT[lb.fmt], isOpen = open === lb.id;
          const shown = new Set(podium(rows).map((r) => r.player_id)), rest = rows.filter((r) => !shown.has(r.player_id)).slice(0, 12);
          return <div className="panel" key={lb.id}>
            <button className="link" style={{ width: "100%", textAlign: "left", display: "flex", justifyContent: "space-between", fontFamily: "var(--head)", fontSize: "1.1rem", textTransform: "uppercase", color: "var(--text)", minHeight: 36 }} onClick={() => setOpen(isOpen ? "" : lb.id)}>
              <span>{lb.title}{lb.rate ? `  ·  min ${min} apps` : ""}</span><span className="muted">{isOpen ? "−" : "+"}</span></button>
            {isOpen && (rows.length ? <><div style={{ textAlign: "center", margin: ".3rem 0" }}><Icon kind={lb.icon} size={26} /></div><Podium rows={rows} f={f} />
              {rest.map((r) => <div className="lrow" key={r.player_id}><span className="rk">{r.rank}</span><span className="nm">{r.name}</span><span className="vv">{f(r.value)}</span></div>)}</>
              : <div className="muted-s">{lb.rate ? "Nobody qualifies yet." : "Nothing recorded yet."}</div>)}
          </div>; })}
      </> : <>
        {!hof.length && <Empty title="The Hall of Fame awaits" text="Players join it by winning tournaments." />}
        {hof.map((r) => <div className="card" key={r.player_id} style={{ display: "flex", alignItems: "center", gap: ".7rem" }}><Icon kind="trophy" size={32} />
          <div style={{ flex: 1 }}><div style={{ fontFamily: "var(--head)", fontWeight: 800, fontSize: "1.3rem", textTransform: "uppercase" }}>{r.name}</div>
            <div className="muted" style={{ fontSize: ".78rem" }}>{r.appearances} apps · {r.goals} goals · {r.assists} assists</div></div>
          <div className="lime num" style={{ fontFamily: "var(--head)", fontWeight: 800, fontSize: "2rem" }}>{r.tournament_wins}×</div></div>)}
      </>}
    </div>;
  }}</Data>;
}
