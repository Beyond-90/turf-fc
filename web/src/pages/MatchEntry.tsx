import { useMemo, useState } from "react";
import { Crest } from "../components/Crest";
import { Stepper, Tabs, useWrite } from "../components/ui";
import type { Dataset } from "../domain/stats";
import { STATUS_LABELS } from "../domain/tournament";
import type { Match, Squad } from "../domain/types";
import { validateMatchEntry, type EntryStat } from "../domain/validation";
import { queryClient, rpc } from "../lib/api";

interface PS { app: boolean; g: number; a: number; y: number; r: number }
interface State { hs: number; as: number; ph: number; pa: number; status: string; ps: Record<string, PS>; gk: Record<string, string | null> }
const TABS = ["Played", "Goals", "Assists", "Yellow", "Red"] as const;

/** Initial editor state from what is already recorded. With nothing recorded yet, each team's regular keeper
 *  (squad position "GK", set once in Auction & Squads) is pre-selected and marked as played. */
export function initEntry(m: Match, ds: Dataset, squads: Squad[]): State {
  const existing = new Map(ds.stats.filter((s) => s.match_id === m.id).map((s) => [s.player_id, s]));
  const gk: Record<string, string | null> = {};
  for (const tid of [m.home_team_id, m.away_team_id] as string[]) {
    let g = [...existing.values()].find((x) => x.team_id === tid && x.is_goalkeeper)?.player_id ?? null;
    if (!g && ![...existing.values()].some((x) => x.team_id === tid)) g = squads.find((q) => q.team_id === tid && q.assigned_position === "GK")?.player_id ?? null;
    gk[tid] = g;
  }
  const keepers = new Set(Object.values(gk).filter(Boolean));
  const ps: Record<string, PS> = {};
  for (const q of squads) {
    const s = existing.get(q.player_id);
    ps[q.player_id] = { app: !!s || keepers.has(q.player_id), g: s?.goals ?? 0, a: s?.assists ?? 0, y: s?.yellow_cards ?? 0, r: s?.red_cards ?? 0 };
  }
  return { hs: m.home_score ?? 0, as: m.away_score ?? 0, ph: m.home_penalty_score ?? 0, pa: m.away_penalty_score ?? 0, status: m.status === "scheduled" ? "full_time" : m.status, ps, gk };
}

export function MatchEntry({ m, ds, onSaved }: { m: Match; ds: Dataset; onSaved: () => void }) {
  const write = useWrite();
  const squads = useMemo(() => ds.sessionSquads(m.session_id).filter((q) => q.team_id === m.home_team_id || q.team_id === m.away_team_id), [ds, m.session_id, m.home_team_id, m.away_team_id]);
  const [base] = useState(m.version);
  const [st, setSt] = useState<State>(() => initEntry(m, ds, squads));
  const [tab, setTab] = useState<(typeof TABS)[number]>("Played");
  const [errors, setErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const home = ds.teams.get(m.home_team_id as string)!, away = ds.teams.get(m.away_team_id as string)!;
  const set = (p: Partial<State>) => setSt((s) => ({ ...s, ...p }));
  const setP = (pid: string, p: Partial<PS>) => setSt((s) => ({ ...s, ps: { ...s.ps, [pid]: { ...s.ps[pid], ...p } } }));
  const setAll = (v: boolean) => setSt((s) => ({ ...s, ps: Object.fromEntries(Object.entries(s.ps).map(([k, x]) => [k, { ...x, app: v }])) }));
  const pickGk = (tid: string, pid: string | null) => setSt((s) => ({ ...s, gk: { ...s.gk, [tid]: pid }, ps: pid ? { ...s.ps, [pid]: { ...s.ps[pid], app: true } } : s.ps }));

  const stale = m.version !== base;
  const attributed = (tid: string) => squads.filter((q) => q.team_id === tid).reduce((a, q) => a + st.ps[q.player_id].g, 0);
  const field = { Goals: "g", Assists: "a", Yellow: "y", Red: "r" } as const;

  async function save() {
    const problems: string[] = [], stats: (EntryStat & { is_goalkeeper: boolean })[] = [];
    for (const q of squads) {
      const p = st.ps[q.player_id], isGk = st.gk[q.team_id] === q.player_id, name = ds.name(q.player_id);
      if (!p.app && (p.g || p.a || p.y || p.r)) problems.push(`${name} has statistics but isn't marked as played.`);
      if (isGk && !p.app) problems.push(`${name} is the goalkeeper but isn't marked as played.`);
      if (p.app) {
        const conceded = q.team_id === home.id ? st.as : st.hs;
        stats.push({ player_id: q.player_id, team_id: q.team_id, goals: p.g, assists: p.a, yellow_cards: p.y, red_cards: p.r, is_goalkeeper: isGk,
          clean_sheet: isGk && st.status === "full_time" && conceded === 0 ? true : null });
      }
    }
    const noScore = st.status === "scheduled" || st.status === "cancelled";
    if (noScore && (st.hs || st.as || stats.length)) problems.push(`A ${STATUS_LABELS[st.status].toLowerCase()} match can't have scores or stats. Set the scores to 0 and untick players, or choose another status.`);
    const pens = m.match_stage === "final" && st.status === "full_time" && st.hs === st.as ? [st.ph, st.pa] : [null, null];
    problems.push(...validateMatchEntry(home.id, away.id, st.status, noScore ? null : st.hs, noScore ? null : st.as, problems.length ? [] : stats,
      Object.fromEntries(squads.map((q) => [q.player_id, q.team_id])), m.match_stage, pens[0], pens[1]));
    setErrors([...new Set(problems)]);
    if (problems.length) return;
    setBusy(true);
    const ok = await write(() => rpc("save_match_result", { p_match_id: m.id, p_expected_version: base, p_status: st.status, p_home_score: noScore ? null : st.hs,
      p_away_score: noScore ? null : st.as, p_home_pens: pens[0], p_away_pens: pens[1], p_stats: stats }), "Result saved");
    if (ok) { await queryClient.refetchQueries({ queryKey: ["snapshot"] }); onSaved(); }
    setBusy(false);
  }

  const players = (tid: string) => squads.filter((q) => q.team_id === tid);
  return (
    <div className="stack" data-testid="match-entry">
      {stale && <div className="banner warn">⚠️ This match was changed by someone else (version {base} → {m.version}). If you save now the server will reject it.{" "}
        <button className="link" onClick={onSaved}>Reload latest values</button></div>}
      <div className="two">
        {([[home, "hs"], [away, "as"]] as const).map(([t, k]) => <div key={t.id} style={{ textAlign: "center" }}><Crest team={t} size={40} />
          <div style={{ fontFamily: "var(--head)", fontWeight: 700, textTransform: "uppercase" }}>{t.team_name}</div><Stepper big value={st[k]} onChange={(n) => set({ [k]: n })} label={`${t.team_name} score`} /></div>)}
      </div>
      <select aria-label="Match status" value={st.status} onChange={(e) => set({ status: e.target.value })}>{Object.entries(STATUS_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
      {m.match_stage === "final" && st.status === "full_time" && st.hs === st.as && <div><b>Penalty shootout</b> <span className="muted-s">(not counted as goals)</span>
        <div className="two"><Stepper value={st.ph} onChange={(n) => set({ ph: n })} label="home penalties" /><Stepper value={st.pa} onChange={(n) => set({ pa: n })} label="away penalties" /></div></div>}

      <h5>Goalkeepers</h5>
      <div className="two">{([home, away] as const).map((t) => <div className="field" key={t.id}><label>{t.team_name} GK</label>
        <select value={st.gk[t.id] ?? ""} onChange={(e) => pickGk(t.id, e.target.value || null)}><option value="">— none —</option>{players(t.id).map((q) => <option key={q.player_id} value={q.player_id}>{ds.name(q.player_id)}</option>)}</select></div>)}</div>
      <div className="muted-s">Pre-filled from the team's regular keeper (set once under Auction & Squads → Edit squads → GK); change here only if someone else keeps today. A recorded goalkeeper gets a clean sheet automatically when their team concedes 0 in a full-time match.</div>

      <h5>Players</h5>
      <Tabs tabs={[...TABS]} value={tab} onChange={(t) => setTab(t as (typeof TABS)[number])} />
      {tab === "Played" && <div className="two"><button className="btn" onClick={() => setAll(true)}>✅ All played</button><button className="btn" onClick={() => setAll(false)}>Clear all</button></div>}
      {[home, away].map((t) => <div key={t.id}>
        <div className="muted-s" style={{ textTransform: "uppercase", letterSpacing: ".08em", margin: ".5rem 0 .1rem" }}>{t.team_name}</div>
        {!players(t.id).length && <div className="muted-s">No players in this squad yet.</div>}
        {players(t.id).map((q) => {
          const p = st.ps[q.player_id], name = ds.name(q.player_id), isGk = st.gk[t.id] === q.player_id;
          return tab === "Played"
            ? <label className="check erow" key={q.player_id}><input type="checkbox" checked={p.app} onChange={(e) => setP(q.player_id, { app: e.target.checked })} /><span className="n">{name}{isGk ? " 🧤" : ""}</span></label>
            : <div className="erow" key={q.player_id}><div className="n entry-name">{name}{!p.app && <span className="muted"> (not marked played)</span>}</div>
              <Stepper value={p[field[tab]]} onChange={(n) => setP(q.player_id, { [field[tab]]: n })} label={`${name} ${tab}`} /></div>;
        })}</div>)}
      <div className="muted-s">Goals attributed: {home.team_name} {attributed(home.id)}/{st.hs} · {away.team_name} {attributed(away.id)}/{st.as} (any remainder is saved as own/unattributed goals)</div>
      {errors.map((e) => <div className="banner err" key={e}>{e}</div>)}
      <button className="btn primary" disabled={busy} onClick={save}>{busy ? "Saving…" : "Save result"}</button>
    </div>);
}
