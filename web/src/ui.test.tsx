// @vitest-environment jsdom
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const rpcMock = vi.fn(async (..._a: unknown[]) => null);
vi.mock("./lib/api", () => ({
  rpc: (...a: unknown[]) => rpcMock(...a), insert: vi.fn(), update: vi.fn(), remove: vi.fn(), upsert: vi.fn(),
  queryClient: { refetchQueries: vi.fn(async () => {}), invalidateQueries: vi.fn() },
}));
vi.mock("./lib/supabase", () => ({ supabase: {}, isConfigured: true }));

import { TimePicker } from "./components/forms";
import { ToastProvider } from "./components/ui";
import { Dataset } from "./domain/stats";
import type { Snapshot } from "./domain/types";
import { MatchEntry } from "./pages/MatchEntry";
import { MemoryRouter } from "react-router-dom";
import { useState } from "react";

const snap: Partial<Snapshot> = {
  players: ["Rongeet", "Aishik", "Dimpy", "Deepak"].map((n, i) => ({ id: `p${i}`, name: n })),
  sessions: [{ id: "s", name: "S", session_date: "2026-12-13", status: "ongoing", auction_budget: 120 } as any],
  teams: [{ id: "tA", session_id: "s", team_name: "Team A", primary_colour: "#111", secondary_colour: "#fff", sort_order: 0 }, { id: "tB", session_id: "s", team_name: "Team B", primary_colour: "#e11", secondary_colour: "#fff", sort_order: 1 }] as any,
  squads: [
    { id: "q0", session_id: "s", team_id: "tA", player_id: "p0", auction_price: 0, assigned_position: null },
    { id: "q1", session_id: "s", team_id: "tA", player_id: "p1", auction_price: 0, assigned_position: "GK" },     // Team A's regular keeper
    { id: "q2", session_id: "s", team_id: "tB", player_id: "p2", auction_price: 0, assigned_position: null },
    { id: "q3", session_id: "s", team_id: "tB", player_id: "p3", auction_price: 0, assigned_position: null },
  ],
  matches: [{ id: "m1", session_id: "s", match_number: 1, match_stage: "league", home_team_id: "tA", away_team_id: "tB", status: "scheduled", home_score: null, away_score: null, version: 3 }] as any,
  player_match_stats: [], session_results: [],
};
const ds = new Dataset(snap);
const m = ds.matches.get("m1")!;
const ui = () => render(<MemoryRouter><ToastProvider><MatchEntry m={m} ds={ds} onSaved={() => {}} /></ToastProvider></MemoryRouter>);

beforeEach(() => rpcMock.mockClear());
afterEach(cleanup);

describe("match entry", () => {
  it("pre-selects the squad's regular keeper and has no per-player 'played' step or match clock", () => {
    ui();
    const selects = screen.getAllByRole("combobox") as HTMLSelectElement[];
    const aGk = selects.find((s) => [...s.options].some((o) => o.text === "Aishik"))!;
    expect(aGk.value).toBe("p1");
    const bGk = selects.find((s) => [...s.options].some((o) => o.text === "Dimpy"))!;
    expect(bGk.value).toBe("");                                   // no regular keeper set for Team B
    expect(screen.queryByText("✅ All played")).toBeNull();
    expect(screen.queryByRole("tab", { name: "Played" })).toBeNull();
    const status = screen.getByLabelText("Match status") as HTMLSelectElement;
    expect([...status.options].map((o) => o.value)).toEqual(["scheduled", "live", "full_time", "cancelled"]);   // no half-time
    expect(status.value).toBe("full_time");
  });

  it("saves one atomic RPC with scores, stats for the whole squad, keeper flag and an automatic clean sheet", async () => {
    const u = userEvent.setup();
    ui();
    await u.click(screen.getByRole("button", { name: "Increase Team A score" }));          // 1-0
    await u.click(screen.getByRole("button", { name: "Increase Rongeet Goals" }));
    await u.click(screen.getByRole("button", { name: "Save result" }));
    await waitFor(() => expect(rpcMock).toHaveBeenCalledTimes(1));
    const [name, args] = rpcMock.mock.calls[0] as [string, any];
    expect(name).toBe("save_match_result");
    expect(args).toMatchObject({ p_match_id: "m1", p_expected_version: 3, p_status: "full_time", p_home_score: 1, p_away_score: 0, p_home_pens: null, p_away_pens: null });
    expect(args.p_stats).toHaveLength(4);                                                   // everyone in both squads
    const aish = args.p_stats.find((s: any) => s.player_id === "p1");
    expect(aish).toMatchObject({ is_goalkeeper: true, clean_sheet: true, team_id: "tA" });   // A conceded 0
    expect(args.p_stats.find((s: any) => s.player_id === "p0").goals).toBe(1);
    expect(args.p_stats.every((s: any) => s.player_id === "p1" || s.clean_sheet == null)).toBe(true);
  });

  it("blocks bad data before calling the server", async () => {
    const u = userEvent.setup();
    ui();
    await u.click(screen.getByRole("button", { name: "Increase Rongeet Goals" }));           // goal with a 0-0 scoreline
    await u.click(screen.getByRole("button", { name: "Save result" }));
    expect(await screen.findByText(/exceed the home score/)).toBeTruthy();
    expect(rpcMock).not.toHaveBeenCalled();
  });

  it("cancelling a match sends no score and no stats", async () => {
    const u = userEvent.setup();
    ui();
    await u.selectOptions(screen.getByLabelText("Match status"), "cancelled");
    await u.click(screen.getByRole("button", { name: "Save result" }));
    await waitFor(() => expect(rpcMock).toHaveBeenCalledTimes(1));
    expect((rpcMock.mock.calls[0] as [string, any])[1]).toMatchObject({ p_status: "cancelled", p_home_score: null, p_away_score: null, p_stats: [] });
  });
});

describe("12-hour time picker", () => {
  function Host() { const [v, setV] = useState("17:00"); return <><TimePicker label="Start" value={v} onChange={setV} /><output data-testid="v">{v}</output></>; }
  it("turns 6 : 30 PM into 18:30 and 12 AM into 00:xx", async () => {
    const u = userEvent.setup();
    render(<Host />);
    await u.selectOptions(screen.getByLabelText("Start hour"), "6");
    await u.selectOptions(screen.getByLabelText("Start minute"), "30");
    expect(within(document.body).getByTestId("v").textContent).toBe("18:30");
    await u.selectOptions(screen.getByLabelText("Start AM or PM"), "AM");
    expect(within(document.body).getByTestId("v").textContent).toBe("06:30");
    await u.selectOptions(screen.getByLabelText("Start hour"), "12");
    expect(within(document.body).getByTestId("v").textContent).toBe("00:30");
  });
});

import { fireEvent } from "@testing-library/react";
import { CreateTournament, ManageSession } from "./pages/Admin";
import * as api from "./lib/api";

describe("create tournament from a pasted team list", () => {
  it("sends the December Tournament: 3 teams, double round robin + final inside the 210 min booking", async () => {
    const u = userEvent.setup();
    const empty = new Dataset({ players: [], sessions: [], teams: [], squads: [], matches: [], player_match_stats: [], session_results: [] });
    render(<MemoryRouter><ToastProvider><CreateTournament ds={empty} /></ToastProvider></MemoryRouter>);
    fireEvent.change(screen.getByPlaceholderText("December Tournament"), { target: { value: "December Tournament" } });
    fireEvent.change(screen.getByLabelText("Team list"), { target: { value: "Team 1 - black\nRongeet\naishik\nbhaswar\n\nTeam 2 - red\nDimpy\ndeepak\ndebu\n\nTeam 3 - blue\nSoham\nmoitra\nsanjiv gk\n" } });
    expect(await screen.findByText(/Fits the booking/)).toBeTruthy();
    await u.click(screen.getByRole("button", { name: "Create tournament" }));
    await waitFor(() => expect(rpcMock).toHaveBeenCalledTimes(1));
    const [name, a] = rpcMock.mock.calls[0] as [string, any];
    expect(name).toBe("create_session_full");
    expect(a.p_session).toMatchObject({ name: "December Tournament", start_time: "17:00", booking_duration: 210, half_duration: 11, halftime_duration: 1.5, match_break_duration: 3, buffer_duration: 27.5, final_required: true });
    expect(a.p_teams.map((t: any) => [t.team_name, t.captain_name, t.players.length])).toEqual([["Team Rongeet", "Rongeet", 3], ["Team Dimpy", "Dimpy", 3], ["Team Soham", "Soham", 3]]);
    expect(a.p_teams[2].players.find((p: any) => p.name.startsWith("Sanjiv")).position).toBe("GK");
    expect(a.p_fixtures).toHaveLength(7);
    expect(a.p_fixtures.filter((f: any) => f.match_stage === "final")).toHaveLength(1);
    const last = a.p_fixtures[6], first = a.p_fixtures[0];
    const mins = (new Date(last.scheduled_end).getTime() - new Date(first.scheduled_start).getTime()) / 60000;
    expect(mins + 27.5).toBe(210);                                // matches + gaps + buffer fill the booking exactly
  });
});

describe("changing the session start time", () => {
  const base = (matchOverrides: object = {}) => new Dataset({
    players: [], squads: [], player_match_stats: [], session_results: [],
    sessions: [{ id: "s", name: "December Tournament", session_date: "2026-12-13", venue: "Axis", start_time: "06:30:00", booking_duration: 210, tournament_format: "single_round_robin_final",
      half_duration: 11, halftime_duration: 1.5, match_break_duration: 3, buffer_duration: 27.5, auction_budget: 120, final_required: false, status: "ongoing" } as any],
    teams: ["tA", "tB", "tC"].map((id, i) => ({ id, session_id: "s", team_name: `Team ${i}`, primary_colour: "#111", secondary_colour: "#fff", sort_order: i })) as any,
    matches: [{ id: "m1", session_id: "s", match_number: 1, match_stage: "league", home_team_id: "tA", away_team_id: "tB", status: "scheduled", home_score: null, away_score: null, version: 1,
      scheduled_start: "2026-12-13T01:00:00Z", scheduled_end: "2026-12-13T01:25:00Z", ...matchOverrides }] as any,
  });
  const open = (d: Dataset) => render(<MemoryRouter><ToastProvider><ManageSession ds={d} s={d.sessions.get("s")!} /></ToastProvider></MemoryRouter>);

  it("moves the unplayed fixtures to the new time when AM is changed to PM", async () => {
    const u = userEvent.setup();
    const update = vi.mocked(api.update); update.mockClear();
    open(base());
    await u.selectOptions(screen.getByLabelText("Booking start AM or PM"), "PM");
    await u.click(screen.getByRole("button", { name: "Save session" }));
    await waitFor(() => expect(rpcMock).toHaveBeenCalledTimes(1));
    expect(update.mock.calls[0][2]).toMatchObject({ start_time: "18:30" });
    const [name, a] = rpcMock.mock.calls[0] as [string, any];
    expect(name).toBe("replace_fixtures");
    expect(new Date(a.p_matches[0].scheduled_start).toISOString()).toBe("2026-12-13T13:00:00.000Z");   // 18:30 IST
    expect(a.p_matches).toHaveLength(3);
  });

  it("leaves fixtures alone once a match has been played", async () => {
    const u = userEvent.setup();
    open(base({ status: "full_time", home_score: 1, away_score: 0 }));
    await u.selectOptions(screen.getByLabelText("Booking start AM or PM"), "PM");
    await u.click(screen.getByRole("button", { name: "Save session" }));
    expect(await screen.findByText(/existing fixture times were not changed/)).toBeTruthy();
    expect(rpcMock).not.toHaveBeenCalled();
  });
});
