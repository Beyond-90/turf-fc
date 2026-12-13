import { addMinutes } from "./time";

export const FORMATS: Record<string, { label: string; legs: number }> = {
  double_round_robin_final: { label: "Double round robin + final", legs: 2 },
  single_round_robin_final: { label: "Single round robin + final", legs: 1 },
  triple_round_robin_final: { label: "Triple round robin + final", legs: 3 },
};

export interface Timing { start: Date; booking: number; half: number; halftime: number; break: number; buffer: number }
export const matchMinutes = (t: Timing) => 2 * t.half + t.halftime;

export interface Fixture {
  match_number: number; match_stage: "league" | "final"; home_team_id: string | null; away_team_id: string | null;
  scheduled_start: Date; scheduled_end: Date; resting_team_ids: string[];
}

/** Buffer that exactly fills the booking after play, half-times and changeovers (never negative). */
export function autoBuffer(t: Timing, leagueMatches: number, finalRequired: boolean): number {
  const n = leagueMatches + (finalRequired ? 1 : 0);
  const used = n * (2 * t.half + t.halftime) + Math.max(n - 1, 0) * t.break;
  return Math.max(Math.round((t.booking - used) * 10) / 10, 0);
}

/** Circle method; odd team counts get a rotating bye. */
export function roundRobinRounds(teamIds: string[]): [string, string][][] {
  const teams = [...teamIds];
  let arr: (string | null)[] = teams.length % 2 === 1 ? [null, ...teams] : teams.slice();
  const n = arr.length;
  const rounds: [string, string][][] = [];
  for (let r = 0; r < n - 1; r++) {
    const pairs: [string, string][] = [];
    for (let i = 0; i < Math.floor(n / 2); i++) {
      const a = arr[i], b = arr[n - 1 - i];
      if (a === null || b === null) continue;
      pairs.push([a, b]);
    }
    rounds.push(pairs);
    arr = [arr[0], ...arr.slice(2), arr[1]];
  }
  return rounds;
}

export function leaguePairs(teamIds: string[], legs: number): [string, string][] {
  const rounds = roundRobinRounds(teamIds);
  const out: [string, string][] = [];
  for (let leg = 0; leg < legs; leg++)
    for (const rnd of rounds) for (const [h, a] of rnd) out.push(leg % 2 === 0 ? [h, a] : [a, h]);
  return out;
}

export function timeBudget(t: Timing, leagueMatches: number, finalRequired: boolean) {
  const n = leagueMatches + (finalRequired ? 1 : 0);
  const playing = n * 2 * t.half, halftime = n * t.halftime, breaks = Math.max(n - 1, 0) * t.break;
  const total = playing + halftime + breaks + t.buffer;
  return {
    matches: n, playing, halftime, breaks, buffer: t.buffer, total, booking: t.booking, fits: total <= t.booking,
    overrun: Math.max(total - t.booking, 0), spare: Math.max(t.booking - total, 0), ends: addMinutes(t.start, total),
  };
}

export function generateFixtures(teamIds: string[], t: Timing, fmt = "double_round_robin_final", finalRequired = true): Fixture[] {
  if (!FORMATS[fmt]) throw new Error(`Unknown tournament format: ${fmt}`);
  if (teamIds.length < 2 || new Set(teamIds).size !== teamIds.length) throw new Error("Need at least two distinct teams");
  const pairs = leaguePairs(teamIds, FORMATS[fmt].legs);
  const stride = matchMinutes(t) + t.break;
  const out: Fixture[] = pairs.map(([h, a], i) => {
    const start = addMinutes(t.start, i * stride);
    return { match_number: i + 1, match_stage: "league", home_team_id: h, away_team_id: a, scheduled_start: start,
      scheduled_end: addMinutes(start, matchMinutes(t)), resting_team_ids: teamIds.filter((x) => x !== h && x !== a) };
  });
  if (finalRequired) {
    const start = addMinutes(t.start, pairs.length * stride);
    out.push({ match_number: pairs.length + 1, match_stage: "final", home_team_id: null, away_team_id: null, scheduled_start: start,
      scheduled_end: addMinutes(start, matchMinutes(t)), resting_team_ids: [] });
  }
  return out;
}

/** Payload for the replace_fixtures RPC. */
export const fixturesToPayload = (fx: Fixture[]) => fx.map((f) => ({
  match_number: f.match_number, match_stage: f.match_stage, home_team_id: f.home_team_id ?? "", away_team_id: f.away_team_id ?? "",
  scheduled_start: f.scheduled_start.toISOString(), scheduled_end: f.scheduled_end.toISOString(),
}));
