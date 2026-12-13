import type { Match, StandingRow, Team } from "./types";

export const WIN_PTS = 3, DRAW_PTS = 1;
export const STATUS_LABELS: Record<string, string> = { scheduled: "Scheduled", live: "Live", half_time: "Half-time", full_time: "Full-time", cancelled: "Cancelled" };
export const SESSION_STATUSES = ["draft", "upcoming", "ongoing", "completed", "cancelled"] as const;

/** Played = full-time with both scores recorded. An unplayed match is not a 0-0 draw. */
export const isPlayed = (m: Partial<Match>): boolean => m.status === "full_time" && m.home_score != null && m.away_score != null;

export function matchWinner(m: Match): string | null {
  if (!isPlayed(m)) return null;
  const hs = m.home_score as number, as = m.away_score as number;
  if (hs !== as) return hs > as ? m.home_team_id : m.away_team_id;
  const hp = m.home_penalty_score, ap = m.away_penalty_score;
  if (m.match_stage === "final" && hp != null && ap != null && hp !== ap) return hp > ap ? m.home_team_id : m.away_team_id;
  return null;
}

interface Row { team_id: string; P: number; W: number; D: number; L: number; GF: number; GA: number; GD: number; Pts: number; results: string[] }

function table(teamIds: Iterable<string>, matches: Match[]): Record<string, Row> {
  const t: Record<string, Row> = {};
  for (const id of teamIds) t[id] = { team_id: id, P: 0, W: 0, D: 0, L: 0, GF: 0, GA: 0, GD: 0, Pts: 0, results: [] };
  for (const m of [...matches].sort((a, b) => (a.match_number ?? 0) - (b.match_number ?? 0))) {
    const h = m.home_team_id as string, a = m.away_team_id as string;
    if (!(h in t) || !(a in t)) continue;
    const hs = m.home_score as number, as = m.away_score as number;
    for (const [tid, gf, ga] of [[h, hs, as], [a, as, hs]] as const) {
      const r = t[tid];
      r.P++; r.GF += gf; r.GA += ga; r.GD = r.GF - r.GA;
      if (gf > ga) { r.W++; r.Pts += WIN_PTS; r.results.push("W"); }
      else if (gf === ga) { r.D++; r.Pts += DRAW_PTS; r.results.push("D"); }
      else { r.L++; r.results.push("L"); }
    }
  }
  return t;
}

const baseKey = (r: Row): number[] => [r.Pts, r.GD, r.GF];
const cmpDesc = (a: number[], b: number[]) => { for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return b[i] - a[i]; return 0; };
const eq = (a: number[], b: number[]) => a.length === b.length && a.every((x, i) => x === b[i]);

function groupBy<T>(items: T[], key: (x: T) => number[]): T[][] {
  const groups: T[][] = [];
  let last: number[] | null = null;
  for (const it of items) {
    const k = key(it);
    if (groups.length && last && eq(k, last)) groups[groups.length - 1].push(it);
    else { groups.push([it]); last = k; }
  }
  return groups;
}

/** Rank by Pts, GD, GF, head-to-head, then admin tie-break. Unresolved ties are flagged, never alphabetical. The final never counts. */
export function computeStandings(teams: Team[], matches: Match[]): StandingRow[] {
  const ordered = [...teams].sort((a, b) => (a.sort_order ?? 0) - (b.sort_order ?? 0) || (a.team_name < b.team_name ? -1 : a.team_name > b.team_name ? 1 : 0));
  const league = matches.filter((m) => m.match_stage === "league" && isPlayed(m));
  const tbl = table(ordered.map((t) => t.id), league);
  const info = Object.fromEntries(ordered.map((t) => [t.id, t]));
  const idx = Object.fromEntries(ordered.map((t, i) => [t.id, i]));
  const rows = Object.values(tbl).sort((a, b) => cmpDesc(baseKey(a), baseKey(b)) || idx[a.team_id] - idx[b.team_id]);
  const out: (Row & { decided_by: string; unresolved: boolean })[] = [];
  for (const g of groupBy(rows, baseKey)) {
    if (g.length === 1) { out.push({ ...g[0], decided_by: "standard", unresolved: false }); continue; }
    const ids = new Set(g.map((r) => r.team_id));
    const h2h = table(ids, league.filter((m) => ids.has(m.home_team_id as string) && ids.has(m.away_team_id as string)));
    const sorted = [...g].sort((a, b) => cmpDesc(baseKey(h2h[a.team_id]), baseKey(h2h[b.team_id])) || idx[a.team_id] - idx[b.team_id]);
    for (const sub of groupBy(sorted, (r) => baseKey(h2h[r.team_id]))) {
      if (sub.length === 1) { out.push({ ...sub[0], decided_by: "head_to_head", unresolved: false }); continue; }
      const ranks = sub.map((r) => info[r.team_id].tiebreak_rank);
      if (ranks.every((x) => x != null) && new Set(ranks).size === ranks.length) {
        [...sub].sort((a, b) => (info[a.team_id].tiebreak_rank as number) - (info[b.team_id].tiebreak_rank as number))
          .forEach((r) => out.push({ ...r, decided_by: "admin", unresolved: false }));
      } else sub.forEach((r) => out.push({ ...r, decided_by: "tied", unresolved: true }));
    }
  }
  return out.map((r, i) => ({ team_id: r.team_id, team_name: info[r.team_id].team_name, rank: i + 1, P: r.P, W: r.W, D: r.D, L: r.L, GF: r.GF, GA: r.GA,
    GD: r.GD, Pts: r.Pts, form: r.results.slice(-5), unresolved: r.unresolved, decided_by: r.decided_by }));
}

export function leagueProgress(matches: Match[]) {
  const league = matches.filter((m) => m.match_stage === "league");
  const played = league.filter(isPlayed).length, cancelled = league.filter((m) => m.status === "cancelled").length;
  return { total: league.length, played, cancelled, complete: league.length > 0 && played + cancelled === league.length && played > 0 };
}

export type Qualification =
  | { status: "pending"; finalists: null; message: string }
  | { status: "tie"; finalists: null; tied: string[]; message: string }
  | { status: "ready"; finalists: string[]; message: string };

function unresolvedGroups(rows: StandingRow[]): StandingRow[][] {
  const groups: StandingRow[][] = [];
  let cur: StandingRow[] = [];
  for (const r of rows) {
    const last = cur[cur.length - 1];
    if (r.unresolved && last && last.Pts === r.Pts && last.GD === r.GD && last.GF === r.GF) cur.push(r);
    else if (r.unresolved) { if (cur.length) groups.push(cur); cur = [r]; }
    else if (cur.length) { groups.push(cur); cur = []; }
  }
  if (cur.length) groups.push(cur);
  return groups.filter((g) => g.length > 1);
}

export function qualification(rows: StandingRow[], matches: Match[], places = 2): Qualification {
  const prog = leagueProgress(matches);
  if (!prog.complete) return { status: "pending", finalists: null, message: `${prog.played}/${prog.total} league matches played` };
  for (const g of unresolvedGroups(rows)) {
    const ranks = g.map((r) => r.rank);
    if (Math.min(...ranks) <= places && places < Math.max(...ranks))
      return { status: "tie", finalists: null, tied: g.map((r) => r.team_id),
        message: `Qualification tie between ${g.map((r) => r.team_name).join(", ")}: an administrator must confirm the tie-break.` };
  }
  return { status: "ready", finalists: rows.slice(0, places).map((r) => r.team_id), message: "Finalists confirmed" };
}

export type FinalState = { action: "none" } | { action: "set" | "update" | "confirm_reset"; home: string; away: string };

export function finalState(final: Match | null, qual: Qualification): FinalState {
  if (!final || qual.status !== "ready") return { action: "none" };
  const want = qual.finalists, have = [final.home_team_id, final.away_team_id];
  if (!have.some(Boolean)) return { action: "set", home: want[0], away: want[1] };
  if (have.length === want.length && want.every((w) => have.includes(w))) return { action: "none" };
  const hasResult = final.status !== "scheduled" || final.home_score != null;
  return { action: hasResult ? "confirm_reset" : "update", home: want[0], away: want[1] };
}

export function championAndRunnerUp(final: Match | null): [string | null, string | null] {
  const w = final ? matchWinner(final) : null;
  if (!w || !final) return [null, null];
  return [w, w === final.home_team_id ? final.away_team_id : final.home_team_id];
}
