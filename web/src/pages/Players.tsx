import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Jersey } from "../components/Crest";
import { initials } from "../components/Crest";
import { Icon } from "../components/Icons";
import { Empty, Pill, Section, Tiles } from "../components/ui";
import { leaderboard, playerHistory, playerTotals, type Dataset } from "../domain/stats";
import { fmtDate } from "../domain/time";
import type { Player } from "../domain/types";
import { Data } from "./shared";

const avatarText = (n: string) => { const p = n.replace(/\./g, " ").split(/\s+/).filter(Boolean); return p.length ? (p[0][0] + (p[1]?.[0] ?? "")).toUpperCase() : "?"; };
const Avatar = ({ p }: { p: Player }) => <div className="avatar">{p.profile_image_url ? <img src={p.profile_image_url} alt={p.name} loading="lazy" /> : avatarText(p.name)}</div>;

function Chart({ items }: { items: { label: string; goals: number; assists: number }[] }) {
  const max = Math.max(1, ...items.flatMap((i) => [i.goals, i.assists]));
  return <div className="card"><div className="row" style={{ fontSize: ".72rem", gap: ".8rem" }}><span><i style={{ background: "#C5F43D" }} className="kcard" /> Goals</span><span><i style={{ background: "#22C55E" }} className="kcard" /> Assists</span></div>
    <div className="chart">{items.map((i) => <div className="b" key={i.label}><div className="bars"><i title={`${i.goals} goals`} style={{ height: `${(i.goals / max) * 100}%`, background: "#C5F43D" }} /><i title={`${i.assists} assists`} style={{ height: `${(i.assists / max) * 100}%`, background: "#22C55E" }} /></div><div className="lb">{i.label}</div></div>)}</div></div>;
}

function Profile({ ds, pid }: { ds: Dataset; pid: string }) {
  const p = ds.players.get(pid)!, t = playerTotals(ds).get(pid)!, h = playerHistory(ds, pid);
  const boot = leaderboard(ds, "goals"), isBoot = boot.some((r) => r.player_id === pid && r.rank === 1);
  return <div className="stack">
    <Link to="/players">← All players</Link>
    <div className="pcard">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
        <div><div className="pos">{p.preferred_position || "—"}</div><div className="jn">{p.jersey_number != null ? `#${p.jersey_number}` : ""}</div></div><Avatar p={p} />
        <div style={{ textAlign: "right" }} className="muted"><div style={{ fontSize: ".7rem", textTransform: "uppercase", letterSpacing: ".08em" }}>Current team</div><div style={{ fontWeight: 700, color: "var(--text)" }}>{h.current_team || "—"}</div></div></div>
      <div className="pname">{p.name}</div>{p.nickname && <div className="muted" style={{ fontSize: ".85rem" }}>“{p.nickname}”</div>}
      <div className="stats"><div><b>{t.appearances}</b><span>Apps</span></div><div><b>{t.goals}</b><span>Goals</span></div><div><b>{t.assists}</b><span>Assists</span></div><div><b>{t.wins}</b><span>Wins</span></div></div>
      <div className="badges">{t.tournament_wins > 0 && <Pill kind="gold"><Icon kind="trophy" size={14} /> {t.tournament_wins}× champion</Pill>}{isBoot && <Pill kind="ft"><Icon kind="boot" size={14} /> Golden Boot</Pill>}{p.is_active === false && <Pill>Inactive</Pill>}</div>
    </div>
    <Section title="Career" />
    <Tiles cls="g3" items={[[t.appearances, "Appearances"], [t.goals, "Goals", true], [t.assists, "Assists", true], [t.goals_per_match.toFixed(2), "Goals / match"], [t.assists_per_match.toFixed(2), "Assists / match"],
      [t.wins, "Wins"], [`${t.win_pct.toFixed(0)}%`, "Win %"], [t.tournament_wins, "Tournament wins"], [t.yellow_cards, "Yellow cards"], [t.red_cards, "Red cards"], [t.clean_sheets, "Clean sheets"], [t.highest_price || "—", "Highest price"]]} />
    <div className="muted" style={{ fontSize: ".78rem" }}>Average auction price: <b style={{ color: "var(--text)" }}>{t.avg_price.toFixed(1)}</b> credits over {t.sessions_in_squad} squad(s). All numbers are calculated from recorded matches only.</div>
    {h.sessions.length > 0 && <><Section title="By session" /><Chart items={h.sessions.map((s: any) => ({ label: s.session.name, goals: s.goals, assists: s.assists }))} />
      {[...h.sessions].reverse().map((s: any) => <div className="ev" key={s.session_id}><span className="muted" style={{ width: "5.2rem" }}>{fmtDate(s.session.session_date)}</span><b>{s.team || "—"}</b>{s.trophy && <Icon kind="trophy" size={16} />}
        <span className="muted" style={{ fontSize: ".78rem" }}>{s.apps} apps · {s.goals}G {s.assists}A · {s.yellow}Y {s.red}R</span><span style={{ marginLeft: "auto", color: "var(--gold)" }} className="num">{s.price} cr</span></div>)}</>}
    <Section title="Recent matches" />
    {!h.recent.length && <div className="muted-s">No completed matches yet.</div>}
    {h.recent.slice(0, 8).map((r: any, i: number) => <div className="ev" key={i}><span style={{ color: { W: "var(--pitch)", D: "var(--muted)", L: "var(--red)" }[r.result as "W"], fontFamily: "var(--head)", fontWeight: 800, width: "1.2rem" }}>{r.result}</span>
      <span>{r.team} {r.score} {r.opponent}</span><span className="muted" style={{ marginLeft: "auto", fontSize: ".8rem" }}>{r.goals}G {r.assists}A{" 🟨".repeat(r.yellow)}{" 🟥".repeat(r.red)}</span></div>)}
  </div>;
}

export default function Players() {
  const { id } = useParams();
  const [q, setQ] = useState(""), [inactive, setInactive] = useState(false);
  return <Data>{(ds) => {
    if (id && ds.players.has(id)) return <Profile ds={ds} pid={id} />;
    if (!ds.players.size) return <><Section title="Players" /><Empty title="No players yet" text="Add players in Admin & Settings." /></>;
    const tot = playerTotals(ds);
    const open = new Set([...ds.sessions.values()].filter((s) => ["draft", "upcoming", "ongoing"].includes(s.status)).map((s) => s.id));
    const list = [...ds.players.values()].sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()))
      .filter((p) => (inactive || p.is_active !== false) && (p.name + (p.nickname ?? "")).toLowerCase().includes(q.toLowerCase()));
    return <div className="stack">
      <Section title="Players" sub={`${ds.players.size} registered`} />
      <input type="text" placeholder="Search players…" aria-label="Search players" value={q} onChange={(e) => setQ(e.target.value)} />
      <label className="check"><input type="checkbox" checked={inactive} onChange={(e) => setInactive(e.target.checked)} /> Include inactive players</label>
      {!list.length && <div className="muted-s">No players match.</div>}
      <div className="pgrid">{list.map((p) => {
        const t = tot.get(p.id)!, sq = [...ds.squads].reverse().find((x) => x.player_id === p.id && open.has(x.session_id)), team = sq ? ds.teams.get(sq.team_id) : null;
        return <Link to={`/players/${p.id}`} key={p.id} className="mini" style={{ color: "inherit" }}><Jersey team={team} label={p.jersey_number ?? initials(p.name)} size={36} />
          <div className="t"><div className="n">{p.name}</div><div className="s">{p.preferred_position || "—"} · {t.appearances} apps · {t.goals} G · {t.assists} A</div></div></Link>; })}</div>
    </div>;
  }}</Data>;
}
