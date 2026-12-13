import { yearOf } from "./time";
import { championAndRunnerUp, isPlayed, matchWinner } from "./tournament";
import type { Match, Player, Result, Session, Snapshot, Squad, Stat, Team } from "./types";

/** Indexed view of the snapshot. Nothing derived here is stored or independently editable. */
export class Dataset {
  players: Map<string, Player>; sessions: Map<string, Session>; teams: Map<string, Team>; squads: Squad[];
  matches: Map<string, Match>; stats: Stat[]; results: Map<string, Result>;

  constructor(snap: Partial<Snapshot>) {
    this.players = new Map((snap.players ?? []).map((p) => [p.id, p]));
    this.sessions = new Map((snap.sessions ?? []).map((s) => [s.id, s]));
    this.teams = new Map((snap.teams ?? []).map((t) => [t.id, t]));
    this.squads = snap.squads ?? [];
    this.matches = new Map((snap.matches ?? []).map((m) => [m.id, m]));
    this.stats = snap.player_match_stats ?? [];
    this.results = new Map((snap.session_results ?? []).map((r) => [r.session_id, r]));
  }
  sessionMatches = (sid: string) => [...this.matches.values()].filter((m) => m.session_id === sid).sort((a, b) => a.match_number - b.match_number);
  sessionTeams = (sid: string) => [...this.teams.values()].filter((t) => t.session_id === sid)
    .sort((a, b) => (a.sort_order ?? 0) - (b.sort_order ?? 0) || (a.team_name < b.team_name ? -1 : 1));
  sessionSquads = (sid: string) => this.squads.filter((q) => q.session_id === sid);
  yearOf = (sid: string) => yearOf(this.sessions.get(sid)?.session_date);
  name = (pid: string) => this.players.get(pid)?.name ?? "?";
}

export interface Filter { sessionId?: string | null; year?: number | null; teamName?: string | null }
export type Row = Stat & { session_id: string; match_stage: string; team_name?: string; won: boolean; drawn: boolean };

export function completedRows(ds: Dataset, f: Filter = {}): Row[] {
  const out: Row[] = [];
  for (const s of ds.stats) {
    if (s.appeared === false) continue;
    const m = ds.matches.get(s.match_id);
    if (!m || !isPlayed(m)) continue;
    if (f.sessionId && m.session_id !== f.sessionId) continue;
    if (f.year && ds.yearOf(m.session_id) !== f.year) continue;
    const team = ds.teams.get(s.team_id);
    if (f.teamName && team?.team_name !== f.teamName) continue;
    const winner = matchWinner(m);
    out.push({ ...s, session_id: m.session_id, match_stage: m.match_stage, team_name: team?.team_name, won: winner === s.team_id, drawn: winner === null });
  }
  return out;
}

export interface Totals {
  appearances: number; goals: number; assists: number; yellow_cards: number; red_cards: number; clean_sheets: number; wins: number; draws: number;
  losses: number; dismissals: number; goals_per_match: number; assists_per_match: number; win_pct: number; tournament_wins: number;
  highest_price: number; avg_price: number; sessions_in_squad: number;
}
const empty = (): Totals => ({ appearances: 0, goals: 0, assists: 0, yellow_cards: 0, red_cards: 0, clean_sheets: 0, wins: 0, draws: 0, losses: 0,
  dismissals: 0, goals_per_match: 0, assists_per_match: 0, win_pct: 0, tournament_wins: 0, highest_price: 0, avg_price: 0, sessions_in_squad: 0 });

export function playerTotals(ds: Dataset, f: Filter = {}): Map<string, Totals> {
  const tot = new Map<string, Totals>([...ds.players.keys()].map((id) => [id, empty()]));
  for (const r of completedRows(ds, f)) {
    let t = tot.get(r.player_id);
    if (!t) { t = empty(); tot.set(r.player_id, t); }
    t.appearances++; t.goals += r.goals; t.assists += r.assists; t.yellow_cards += r.yellow_cards; t.red_cards += r.red_cards;
    if (r.dismissed) t.dismissals++;
    if (r.clean_sheet === true) t.clean_sheets++;
    if (r.won) t.wins++; else if (r.drawn) t.draws++; else t.losses++;
  }
  const prices = new Map<string, number[]>(), tw = new Map<string, number>();
  for (const q of ds.squads) {
    const sid = q.session_id, team = ds.teams.get(q.team_id);
    if (f.sessionId && sid !== f.sessionId) continue;
    if (f.year && ds.yearOf(sid) !== f.year) continue;
    if (f.teamName && team?.team_name !== f.teamName) continue;
    if (ds.sessions.get(sid)?.status === "cancelled") continue;
    prices.set(q.player_id, [...(prices.get(q.player_id) ?? []), q.auction_price]);
    const res = ds.results.get(sid);
    if (res && res.champion_team_id === q.team_id) tw.set(q.player_id, (tw.get(q.player_id) ?? 0) + 1);
  }
  for (const [pid, t] of tot) {
    const a = t.appearances;
    t.goals_per_match = a ? t.goals / a : 0; t.assists_per_match = a ? t.assists / a : 0; t.win_pct = a ? (100 * t.wins) / a : 0;
    t.tournament_wins = tw.get(pid) ?? 0;
    const p = prices.get(pid) ?? [];
    t.highest_price = p.length ? Math.max(...p) : 0; t.avg_price = p.length ? p.reduce((x, y) => x + y, 0) / p.length : 0; t.sessions_in_squad = p.length;
  }
  return tot;
}

export type Ranked = { player_id: string; name: string; rank: number; value: number } & Totals;

/** Competition ranking (1,1,3): equal values share a rank. */
export function rankWithTies(rows: ({ name: string } & Record<string, any>)[], key: keyof Totals): Ranked[] {
  const sorted = [...rows].sort((a, b) => b[key] - a[key] || (a.name.toLowerCase() < b.name.toLowerCase() ? -1 : a.name.toLowerCase() > b.name.toLowerCase() ? 1 : 0));
  let prev: number | null = null, rank = 0;
  return sorted.map((r, i) => { if (r[key] !== prev) { rank = i + 1; prev = r[key]; } return { ...r, rank, value: r[key] } as Ranked; });
}

export const LEADERBOARDS: { id: string; title: string; key: keyof Totals; rate: boolean; fmt: "int" | "2dp" | "1dp" | "pct"; icon: string }[] = [
  { id: "golden_boot", title: "Golden Boot", key: "goals", rate: false, fmt: "int", icon: "boot" },
  { id: "playmaker", title: "Playmaker", key: "assists", rate: false, fmt: "int", icon: "assist" },
  { id: "appearances", title: "Most Appearances", key: "appearances", rate: false, fmt: "int", icon: "shirt" },
  { id: "tournament_wins", title: "Most Tournament Wins", key: "tournament_wins", rate: false, fmt: "int", icon: "trophy" },
  { id: "gpm", title: "Goals per Match", key: "goals_per_match", rate: true, fmt: "2dp", icon: "boot" },
  { id: "apm", title: "Assists per Match", key: "assists_per_match", rate: true, fmt: "2dp", icon: "assist" },
  { id: "win_pct", title: "Win Percentage", key: "win_pct", rate: true, fmt: "pct", icon: "trophy" },
  { id: "clean_sheets", title: "Clean Sheets", key: "clean_sheets", rate: false, fmt: "int", icon: "glove" },
  { id: "yellow", title: "Yellow Cards", key: "yellow_cards", rate: false, fmt: "int", icon: "yellow" },
  { id: "red", title: "Red Cards", key: "red_cards", rate: false, fmt: "int", icon: "red" },
  { id: "price_high", title: "Highest Auction Price", key: "highest_price", rate: false, fmt: "int", icon: "coin" },
  { id: "price_avg", title: "Average Auction Price", key: "avg_price", rate: false, fmt: "1dp", icon: "coin" },
];

export function leaderboard(ds: Dataset, key: keyof Totals, totals?: Map<string, Totals>, minAppearances = 0, rate = false, onlyActive = false): Ranked[] {
  const tot = totals ?? playerTotals(ds);
  const rows: any[] = [];
  for (const [pid, t] of tot) {
    const p = ds.players.get(pid);
    if (!p || (onlyActive && p.is_active === false)) continue;
    if (rate && t.appearances < minAppearances) continue;
    if (t[key] <= 0) continue;
    rows.push({ player_id: pid, name: p.name, ...t });
  }
  return rankWithTies(rows, key);
}

export const podium = (ranked: Ranked[], maxRank = 3) => ranked.filter((r) => r.rank <= maxRank);

export function sessionSummary(ds: Dataset, sid: string) {
  const s = ds.sessions.get(sid) as Session;
  const matches = ds.sessionMatches(sid), played = matches.filter(isPlayed);
  const final = matches.find((m) => m.match_stage === "final") ?? null;
  const res = ds.results.get(sid);
  let champ = res?.champion_team_id ?? null, runner = res?.runner_up_team_id ?? null;
  if (!res && final && isPlayed(final)) [champ, runner] = championAndRunnerUp(final);
  const goals = played.reduce((a, m) => a + (m.home_score as number) + (m.away_score as number), 0);
  const byP = new Map<string, { goals: number; assists: number }>();
  for (const r of completedRows(ds, { sessionId: sid })) {
    const d = byP.get(r.player_id) ?? { goals: 0, assists: 0 };
    d.goals += r.goals; d.assists += r.assists; byP.set(r.player_id, d);
  }
  const top = (k: "goals" | "assists") => {
    const best = Math.max(0, ...[...byP.values()].map((v) => v[k]));
    return { value: best, players: [...byP].filter(([, v]) => v[k] === best && best > 0).map(([p]) => ds.name(p)) };
  };
  let finalScore: string | null = null;
  if (final && isPlayed(final)) {
    finalScore = `${final.home_score}–${final.away_score}`;
    if (final.home_penalty_score != null) finalScore += ` (${final.home_penalty_score}–${final.away_penalty_score} pens)`;
  }
  return { session: s, teams: ds.sessionTeams(sid), matches_total: matches.length, matches_played: played.length, goals, final, champion_id: champ,
    runner_up_id: runner, top_scorer: top("goals"), top_assist: top("assists"), final_score: finalScore };
}
export type SessionSummary = ReturnType<typeof sessionSummary>;

export function overallStats(ds: Dataset) {
  const played = [...ds.matches.values()].filter(isPlayed);
  const goals = played.reduce((a, m) => a + (m.home_score as number) + (m.away_score as number), 0);
  return { sessions: new Set(played.map((m) => m.session_id)).size, matches: played.length, goals, players: ds.players.size,
    tournaments: ds.results.size, avg_goals: played.length ? goals / played.length : 0 };
}

export function hallOfFame(ds: Dataset, minAppearances = 3) {
  const tot = playerTotals(ds);
  const lead = (key: keyof Totals, rate = false) => leaderboard(ds, key, tot, minAppearances, rate).filter((x) => x.rank === 1);
  return { top_scorer: lead("goals"), assist_leader: lead("assists"), most_wins: lead("tournament_wins"), most_apps: lead("appearances"), best_gpm: lead("goals_per_match", true) };
}

export function playerHistory(ds: Dataset, pid: string) {
  const sessions = new Map<string, any>();
  for (const q of ds.squads) {
    if (q.player_id !== pid) continue;
    const res = ds.results.get(q.session_id);
    sessions.set(q.session_id, { session_id: q.session_id, session: ds.sessions.get(q.session_id) as Session, team: ds.teams.get(q.team_id)?.team_name ?? null,
      team_id: q.team_id, price: q.auction_price, position: q.assigned_position, apps: 0, goals: 0, assists: 0, yellow: 0, red: 0,
      trophy: !!(res && res.champion_team_id === q.team_id) });
  }
  const recent: any[] = [];
  for (const r of completedRows(ds)) {
    if (r.player_id !== pid) continue;
    const sd = sessions.get(r.session_id);
    if (sd) { sd.apps++; sd.goals += r.goals; sd.assists += r.assists; sd.yellow += r.yellow_cards; sd.red += r.red_cards; }
    const m = ds.matches.get(r.match_id) as Match;
    const home = m.home_team_id === r.team_id;
    const opp = home ? m.away_team_id : m.home_team_id;
    const [mine, theirs] = home ? [m.home_score, m.away_score] : [m.away_score, m.home_score];
    recent.push({ match: m, opponent: (opp && ds.teams.get(opp)?.team_name) || "?", team: r.team_name, score: `${mine}–${theirs}`,
      result: r.won ? "W" : r.drawn ? "D" : "L", goals: r.goals, assists: r.assists, yellow: r.yellow_cards, red: r.red_cards, when: m.scheduled_start ?? "" });
  }
  recent.sort((a, b) => (a.when < b.when ? 1 : a.when > b.when ? -1 : 0));
  const ordered = [...sessions.values()].sort((a, b) => (a.session.session_date < b.session.session_date ? -1 : a.session.session_date > b.session.session_date ? 1 : 0));
  const open = ordered.filter((s) => ["draft", "upcoming", "ongoing"].includes(s.session.status));
  return { sessions: ordered, recent, current_team: open.length ? open[open.length - 1].team : null };
}
