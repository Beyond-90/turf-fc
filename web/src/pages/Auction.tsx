import { useMemo, useState } from "react";
import { Crest, Jersey } from "../components/Crest";
import { Banner, Empty, Section, useWrite } from "../components/ui";
import { Num } from "../components/forms";
import { useAuth } from "../data/auth";
import { teamBudget, unallocatedPool, validateAllocation } from "../domain/auction";
import type { Dataset } from "../domain/stats";
import { fmtDate } from "../domain/time";
import type { Session } from "../domain/types";
import { insert, rpc } from "../lib/api";
import { Data, SessionPicker, featuredSession } from "./shared";

const POSITIONS = ["", "GK", "DEF", "MID", "FWD"];

function SquadEditor({ ds, s }: { ds: Dataset; s: Session }) {
  const write = useWrite();
  const teams = ds.sessionTeams(s.id), rows = ds.sessionSquads(s.id).slice().sort((a, b) => teams.findIndex((t) => t.id === a.team_id) - teams.findIndex((t) => t.id === b.team_id) || b.auction_price - a.auction_price);
  const init = () => Object.fromEntries(rows.map((q) => [q.id, { team: q.team_id, price: q.auction_price, pos: q.assigned_position ?? "", gk: q.assigned_position === "GK", cap: !!q.is_captain, rm: false }]));
  const [ed, setEd] = useState(init);
  const [ver, setVer] = useState(0);
  const key = rows.map((q) => q.id + q.team_id + q.auction_price + q.assigned_position).join();
  const [seen, setSeen] = useState(key);
  if (seen !== key && ver >= 0) { setSeen(key); setEd(init()); }
  const patch = (id: string, p: object) => setEd((e) => ({ ...e, [id]: { ...e[id], ...p } }));
  const spent = (tid: string) => rows.filter((q) => ed[q.id]?.team === tid && !ed[q.id].rm).reduce((a, q) => a + ed[q.id].price, 0);
  const over = teams.some((t) => spent(t.id) > s.auction_budget);
  const changed = rows.filter((q) => { const e = ed[q.id]; return e && (e.team !== q.team_id || e.price !== q.auction_price || (e.pos || null) !== (q.assigned_position ?? null) || e.cap !== !!q.is_captain || e.rm); });

  const save = async () => {
    const payload = changed.map((q) => { const e = ed[q.id]; let pos: string | null = e.pos || null;
      if (e.gk && q.assigned_position !== "GK") pos = "GK"; else if (!e.gk && q.assigned_position === "GK" && pos === "GK") pos = null;
      return { id: q.id, team_id: e.team, auction_price: e.price, assigned_position: pos, is_captain: e.cap, remove: e.rm }; });
    if (await write(() => rpc("update_squad_rows", { p_session: s.id, p_rows: payload }), `${payload.length} change(s) saved`)) setVer((v) => v + 1);
  };
  return <div className="stack">
    <div className="muted-s"><b>Edit squads</b> — change a cell, then Save. Tick GK once for a team's regular goalkeeper; pick another Team to transfer; tick Remove to drop a player.</div>
    <div className="card table-scroll"><table className="dtable"><thead><tr><th>Player</th><th>Team</th><th>Price</th><th>Pos</th><th>GK</th><th>©</th><th>Remove</th></tr></thead>
      <tbody>{rows.map((q) => { const e = ed[q.id]; if (!e) return null; return <tr key={q.id}>
        <td style={{ whiteSpace: "nowrap" }}>{ds.name(q.player_id)}</td>
        <td><select aria-label="Team" value={e.team} onChange={(x) => patch(q.id, { team: x.target.value })}>{teams.map((t) => <option key={t.id} value={t.id}>{t.team_name}</option>)}</select></td>
        <td><Num label="Price" value={e.price} min={0} step={1} onChange={(n) => patch(q.id, { price: Math.round(n) })} /></td>
        <td><select aria-label="Position" value={e.pos} onChange={(x) => patch(q.id, { pos: x.target.value, gk: x.target.value === "GK" })}>{POSITIONS.map((p) => <option key={p}>{p}</option>)}</select></td>
        <td><input type="checkbox" aria-label="Regular goalkeeper" title="Team's regular goalkeeper — pre-selected in every match" checked={e.gk} onChange={(x) => patch(q.id, { gk: x.target.checked, pos: x.target.checked ? "GK" : e.pos === "GK" ? "" : e.pos })} /></td>
        <td><input type="checkbox" aria-label="Captain" checked={e.cap} onChange={(x) => patch(q.id, { cap: x.target.checked })} /></td>
        <td><input type="checkbox" aria-label="Remove" checked={e.rm} onChange={(x) => patch(q.id, { rm: x.target.checked })} /></td></tr>; })}</tbody></table></div>
    <div className="row wrap">{teams.map((t) => <span key={t.id} className={`pill ${spent(t.id) > s.auction_budget ? "warn" : "ft"}`}>{t.team_name}: {spent(t.id)}/{s.auction_budget} · {rows.filter((q) => ed[q.id]?.team === t.id && !ed[q.id].rm).length} players</span>)}</div>
    {over && <Banner kind="err">A team is over budget — fix prices before saving.</Banner>}
    <button className="btn primary" disabled={over || !changed.length} onClick={save}>Save squad changes{changed.length ? ` (${changed.length})` : ""}</button>
  </div>;
}

function AddToSquad({ ds, s }: { ds: Dataset; s: Session }) {
  const write = useWrite();
  const teams = ds.sessionTeams(s.id), squads = ds.squads, pool = useMemo(() => unallocatedPool([...ds.players.values()].sort((a, b) => a.name.localeCompare(b.name)), squads, s.id), [ds, squads, s.id]);
  const [pid, setPid] = useState(""), [tid, setTid] = useState(""), [price, setPrice] = useState(0), [pos, setPos] = useState(""), [cap, setCap] = useState(false), [err, setErr] = useState<string[]>([]);
  const player = pid || pool[0]?.id || "", team = tid || teams[0]?.id || "";
  if (!pool.length || !teams.length) return <div className="muted-s">Everyone is allocated, or the session has no teams.</div>;
  return <div className="panel stack"><b>Add a player to a squad</b>
    <div className="two"><select aria-label="Player" value={player} onChange={(e) => setPid(e.target.value)}>{pool.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
      <select aria-label="Team" value={team} onChange={(e) => setTid(e.target.value)}>{teams.map((t) => <option key={t.id} value={t.id}>{t.team_name}</option>)}</select></div>
    <div className="two"><div className="field"><label>Auction price</label><Num value={price} min={0} onChange={(n) => setPrice(Math.round(n))} /></div>
      <div className="field"><label>Position</label><select value={pos} onChange={(e) => setPos(e.target.value)}>{POSITIONS.map((p) => <option key={p}>{p}</option>)}</select></div></div>
    <label className="check"><input type="checkbox" checked={cap} onChange={(e) => setCap(e.target.checked)} /> This player is the captain</label>
    {err.map((e) => <Banner kind="err" key={e}>{e}</Banner>)}
    <button className="btn primary" onClick={async () => {
      const errs = validateAllocation(squads, s.id, player, team, price, s.auction_budget); setErr(errs); if (errs.length) return;
      if (await write(() => insert("squads", { session_id: s.id, team_id: team, player_id: player, auction_price: price, assigned_position: pos || null, is_captain: cap }), "Player added to squad")) { setPrice(0); setPos(""); setCap(false); setPid(""); }
    }}>Add to squad</button></div>;
}

export default function Auction() {
  const { isAdmin } = useAuth();
  const [sid, setSid] = useState("");
  return <Data>{(ds) => {
    const feat = featuredSession(ds), id = sid && ds.sessions.has(sid) ? sid : feat?.id ?? "";
    const s = ds.sessions.get(id);
    if (!s) return <><Section title="Auction & Squads" /><Empty title="No sessions yet" text="Create a session first." /></>;
    const teams = ds.sessionTeams(id), squads = ds.sessionSquads(id), pool = unallocatedPool([...ds.players.values()], squads, id);
    return <div className="stack">
      <Section title="Auction & Squads" />
      <SessionPicker ds={ds} value={id} onChange={setSid} />
      <div className="muted" style={{ fontSize: ".8rem" }}>{fmtDate(s.session_date, true)} · budget {s.auction_budget} credits per team · status {s.status}</div>
      {teams.map((t) => { const b = teamBudget(squads, t.id, s.auction_budget), q = squads.filter((x) => x.team_id === t.id);
        return <div className="squad" key={t.id}><div className="hd"><Crest team={t} size={40} /><div><div className="tt">{t.team_name}</div><div className="muted" style={{ fontSize: ".76rem" }}>Captain: {t.captain_name || "—"}{t.captain_is_playing ? " (playing)" : " (not in squad)"}</div></div></div>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: ".85rem" }}><span>Budget used <b className="num">{b.spent} / {b.budget}</b></span><span>Remaining <b className="num" style={{ color: b.over ? "var(--red)" : "var(--lime)" }}>{b.remaining}</b></span><span>Players <b className="num">{b.players}</b></span></div>
          <div className="bar"><i className={b.over ? "over" : ""} style={{ width: `${b.pct}%` }} /></div>
          <div className="pgrid" style={{ marginTop: ".5rem" }}>{q.length ? q.map((x) => { const p = ds.players.get(x.player_id)!; return <div className="jersey" key={x.id}><Jersey team={t} label={p.jersey_number ?? ""} size={30} />
            <span className="jn">{p.name}{x.assigned_position && <span className="muted"> ({x.assigned_position})</span>}{x.is_captain ? " ©" : ""}</span><span className="pr">{x.auction_price}</span></div>; }) : <span className="muted">No players acquired</span>}</div></div>; })}
      <Section title="Unallocated pool" sub={`${pool.length} active players`} />
      {pool.length ? <div className="pgrid">{pool.map((p) => <div className="mini" key={p.id}><div className="t"><div className="n">{p.name}</div><div className="s">{p.preferred_position || "—"}</div></div></div>)}</div> : <span className="muted">Everyone is allocated.</span>}
      {isAdmin && <><Section title="Manage squads" sub="admin" />
        {s.status === "completed" ? <Banner>Completed session — reopen it from Sessions to change squads.</Banner> : <>
          {s.status === "ongoing" && <Banner kind="warn">This session is ongoing. Squad changes affect lineups; players with recorded stats cannot be removed.</Banner>}
          <AddToSquad ds={ds} s={s} /><SquadEditor key={s.id} ds={ds} s={s} /></>}</>}
    </div>;
  }}</Data>;
}
