import { timeBudget, type Timing } from "./fixtures";

const VALID = new Set(["scheduled", "live", "half_time", "full_time", "cancelled"]);
const nonNeg = (v: unknown): v is number => typeof v === "number" && Number.isInteger(v) && v >= 0;

export interface EntryStat { player_id: string; team_id: string; goals?: number; assists?: number; yellow_cards?: number; red_cards?: number; clean_sheet?: boolean | null }

/** Mirrors the database checks so users get friendly messages before a round-trip. */
export function validateMatchEntry(home: string, away: string, status: string, hs: number | null, as: number | null, stats: EntryStat[],
  squadByPlayer: Record<string, string>, stage = "league", homePens: number | null = null, awayPens: number | null = null): string[] {
  const errors: string[] = [];
  if (!VALID.has(status)) return [`Unknown status '${status}'.`];
  if (status === "scheduled" || status === "cancelled") {
    if (hs != null || as != null || stats.length) errors.push(`A ${status} match cannot have a score or player statistics.`);
    return errors;
  }
  if (!(nonNeg(hs) && nonNeg(as))) return ["Scores must be whole numbers, zero or more."];
  const goals: Record<string, number> = { [home]: 0, [away]: 0 };
  const seen = new Set<string>();
  for (const s of stats) {
    if (seen.has(s.player_id)) errors.push("A player appears twice in the statistics.");
    seen.add(s.player_id);
    if (!(s.team_id in goals)) { errors.push("A player is not in either participating team."); continue; }
    if (squadByPlayer[s.player_id] !== s.team_id) errors.push("A player does not belong to that team's squad for this session.");
    for (const k of ["goals", "assists", "yellow_cards", "red_cards"] as const)
      if (!nonNeg(s[k] ?? 0)) errors.push(`${k.replace("_", " ").replace(/^./, (c) => c.toUpperCase())} must be a whole number, zero or more.`);
    goals[s.team_id] += nonNeg(s.goals ?? 0) ? (s.goals ?? 0) : 0;
    if (s.clean_sheet === true && (s.team_id === home ? as : hs) > 0) errors.push("A clean sheet cannot be recorded when the team conceded.");
  }
  if (goals[home] > hs) errors.push(`Home players' goals (${goals[home]}) exceed the home score (${hs}).`);
  if (goals[away] > as) errors.push(`Away players' goals (${goals[away]}) exceed the away score (${as}).`);
  if (homePens != null || awayPens != null) {
    if (stage !== "final") errors.push("Penalty shootouts only apply to the final.");
    else if (status !== "full_time" || hs !== as) errors.push("Penalties are only for a drawn, full-time final.");
    else if (!(nonNeg(homePens) && nonNeg(awayPens)) || homePens === awayPens) errors.push("Penalty scores must be whole numbers and cannot be level.");
  }
  return errors;
}

export function validateSessionConfig(name: string, teams: { team_name: string }[], timing: Timing, nLeague: number, finalRequired: boolean, budget: number) {
  const errors: string[] = [], warnings: string[] = [];
  if (!name.trim()) errors.push("Session name is required.");
  const names = teams.map((t) => t.team_name.trim().toLowerCase());
  if (teams.length < 2) errors.push("At least two teams are required.");
  if (names.some((n) => !n)) errors.push("Every team needs a name.");
  if (new Set(names).size !== names.length) errors.push("Team names must be unique.");
  if (budget < 0) errors.push("Auction budget cannot be negative.");
  const tb = timeBudget(timing, nLeague, finalRequired);
  if (!tb.fits) warnings.push(`This format needs ${tb.total} min but the booking is ${tb.booking} min (${tb.overrun} min over). Shorten matches/breaks or extend the booking.`);
  return { errors, warnings };
}
