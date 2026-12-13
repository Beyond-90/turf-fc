import { describe, expect, it } from "vitest";
import data from "../__fixtures__/parity.json";
import { autoBuffer, generateFixtures, timeBudget, type Timing } from "./fixtures";
import { matchPlayer, parseRoster } from "./roster";
import { Dataset, hallOfFame, LEADERBOARDS, leaderboard, overallStats, playerTotals, sessionSummary } from "./stats";
import { computeStandings, leagueProgress, qualification } from "./tournament";
import { validateMatchEntry } from "./validation";

const D = data as any;

describe("fixtures parity with Python", () => {
  for (const c of D.fixtures) {
    it(`${c.teams.length} teams / ${c.fmt} / final=${c.final}`, () => {
      const t: Timing = { start: new Date(c.timing.start), booking: c.timing.booking, half: c.timing.half, halftime: c.timing.halftime, break: c.timing.break, buffer: c.timing.buffer };
      const fx = generateFixtures(c.teams, t, c.fmt, c.final);
      expect(fx.map((f) => ({ n: f.match_number, stage: f.match_stage, home: f.home_team_id, away: f.away_team_id, rest: f.resting_team_ids })))
        .toEqual(c.fixtures.map((f: any) => ({ n: f.n, stage: f.stage, home: f.home, away: f.away, rest: f.rest })));
      fx.forEach((f, i) => {
        expect(f.scheduled_start.getTime()).toBe(new Date(c.fixtures[i].start).getTime());
        expect(f.scheduled_end.getTime()).toBe(new Date(c.fixtures[i].end).getTime());
      });
      const nl = fx.filter((f) => f.match_stage === "league").length;
      expect(autoBuffer(t, nl, c.final)).toBeCloseTo(c.auto_buffer, 6);
      const b = timeBudget(t, nl, c.final);
      expect(b.total).toBeCloseTo(c.budget.total, 6);
      expect(b.fits).toBe(c.budget.fits);
      expect(b.ends.getTime()).toBe(new Date(c.budget.ends).getTime());
    });
  }
});

describe("standings parity with Python (250 random leagues)", () => {
  it("matches rank, tallies, form, tie flags and qualification", () => {
    for (const [i, c] of D.standings.entries()) {
      const std = computeStandings(c.teams, c.matches);
      const rows = std.map((r) => ({ team_id: r.team_id, rank: r.rank, P: r.P, W: r.W, D: r.D, L: r.L, GF: r.GF, GA: r.GA, GD: r.GD,
        Pts: r.Pts, form: r.form, unresolved: r.unresolved, decided_by: r.decided_by }));
      expect(rows, `scenario ${i}`).toEqual(c.rows);
      const q = qualification(std, c.matches);
      expect(q.status, `qual ${i}`).toBe(c.qual.status);
      expect((q as any).finalists ?? null).toEqual(c.qual.finalists);
      expect((q as any).tied ?? null).toEqual(c.qual.tied);
      expect(leagueProgress(c.matches)).toEqual(c.progress);
    }
  });
});

describe("statistics parity with Python", () => {
  const ds = new Dataset(D.stats.snapshot);
  const tot = playerTotals(ds);
  it("player totals", () => {
    for (const [pid, exp] of Object.entries<any>(D.stats.totals)) {
      const got = tot.get(pid) as any;
      for (const [k, v] of Object.entries<number>(exp)) expect(got[k], `${pid}.${k}`).toBeCloseTo(v, 9);
    }
  });
  it("leaderboards incl. tie-aware ranks", () => {
    for (const lb of LEADERBOARDS) {
      const got = leaderboard(ds, lb.key, tot, 3, lb.rate).map((r) => ({ player_id: r.player_id, rank: r.rank, value: r.value }));
      const exp = D.stats.leaderboards[lb.id];
      expect(got.map((g) => [g.player_id, g.rank]), lb.id).toEqual(exp.map((e: any) => [e.player_id, e.rank]));
      got.forEach((g, i) => expect(g.value).toBeCloseTo(exp[i].value, 9));
    }
  });
  it("session summaries, overall and hall of fame", () => {
    for (const [sid, exp] of Object.entries<any>(D.stats.summaries)) {
      const s = sessionSummary(ds, sid);
      expect({ matches_played: s.matches_played, matches_total: s.matches_total, goals: s.goals, champion_id: s.champion_id, runner_up_id: s.runner_up_id, final_score: s.final_score,
        top_scorer: s.top_scorer, top_assist: s.top_assist }).toEqual(exp);
    }
    const o = overallStats(ds);
    expect(o).toMatchObject({ sessions: D.stats.overall.sessions, matches: D.stats.overall.matches, goals: D.stats.overall.goals, players: D.stats.overall.players, tournaments: D.stats.overall.tournaments });
    expect(o.avg_goals).toBeCloseTo(D.stats.overall.avg_goals, 9);
    const h = hallOfFame(ds, 3);
    for (const [k, ids] of Object.entries<string[]>(D.stats.hof)) expect((h as any)[k].map((r: any) => r.player_id)).toEqual(ids);
  });
  it("scoped totals", () => {
    for (const [pid, g] of Object.entries<number>(D.stats.scoped.session)) expect(playerTotals(ds, { sessionId: "s1" }).get(pid)!.goals).toBe(g);
    for (const [pid, g] of Object.entries<number>(D.stats.scoped.year)) expect(playerTotals(ds, { year: 2026 }).get(pid)!.goals).toBe(g);
  });
});

describe("roster parity with Python", () => {
  it("parses pasted team lists identically", () => {
    for (const c of D.roster.cases) expect(parseRoster(c.text, D.roster.registry)).toEqual(c.teams);
  });
  it("fuzzy matches the same player", () => {
    for (const m of D.roster.match) expect(matchPlayer(m.name, D.roster.registry)?.id ?? null).toBe(m.id);
  });
});

describe("validation parity with Python", () => {
  it("returns the same messages", () => {
    for (const c of D.validation) {
      const [h, a, st, hs, as, stats, sq, stage, hp, ap] = c.args;
      expect(validateMatchEntry(h, a, st, hs, as, stats, sq, stage, hp ?? null, ap ?? null)).toEqual(c.errors);
    }
  });
});
