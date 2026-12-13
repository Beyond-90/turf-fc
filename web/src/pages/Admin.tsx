import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { Banner, Field, Panel, Section, Tabs, useWrite } from "../components/ui";
import { Num, TimePicker } from "../components/forms";
import { useAuth } from "../data/auth";
import { setting } from "../data/snapshot";
import { FORMATS, autoBuffer, fixturesToPayload, generateFixtures, timeBudget, type Fixture, type Timing } from "../domain/fixtures";
import { parseRoster, rosterProblems, type RosterTeam } from "../domain/roster";
import type { Dataset } from "../domain/stats";
import { combineIst, fmtMin, fmtTime, todayIst } from "../domain/time";
import { SESSION_STATUSES } from "../domain/tournament";
import type { Session, Snapshot } from "../domain/types";
import { validateSessionConfig } from "../domain/validation";
import { insert, remove, rpc, update, upsert } from "../lib/api";
import { supabase } from "../lib/supabase";
import { Data, SessionPicker, featuredSession } from "./shared";

const POSITIONS = ["", "GK", "DEF", "MID", "FWD"];
const DEFAULT_TEAMS: [string, string][] = [["Team A", "#C5F43D"], ["Team B", "#38BDF8"], ["Team C", "#F97316"], ["Team D", "#A855F7"], ["Team E", "#EF4444"], ["Team F", "#22C55E"], ["Team G", "#FACC15"], ["Team H", "#EC4899"]];

// ------------------------------------------------------------------ login
function Login() {
  const { signIn, signUp } = useAuth();
  const [sp, setSp] = useSearchParams();
  const invite = sp.get("invite") ?? "";
  const [tab, setTab] = useState(invite ? "Create account" : "Sign in");
  const [email, setEmail] = useState(""), [pw, setPw] = useState(""), [code, setCode] = useState(invite), [msg, setMsg] = useState<{ ok: boolean; t: string } | null>(null), [busy, setBusy] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setMsg(null);
    try {
      if (tab === "Sign in") { await signIn(email, pw, code); sp.delete("invite"); setSp(sp, { replace: true }); }
      else if (pw.length < 8) setMsg({ ok: false, t: "Password must be at least 8 characters." });
      else setMsg({ ok: true, t: await signUp(email, pw) });
    } catch (err: any) { setMsg({ ok: false, t: err.message }); }
    setBusy(false);
  }
  return <div className="stack"><Section title="Administrator" sub="sign in" />
    <div className="muted-s">Viewing never needs a login. Admins sign in; new admins create an account using an invite link from an existing admin.</div>
    <Tabs tabs={["Sign in", "Create account"]} value={tab} onChange={(t) => { setTab(t); setMsg(null); }} />
    {invite && tab === "Create account" && <Banner kind="ok">You have an invite code — create your account, confirm your email, then sign in on the other tab.</Banner>}
    <form className="stack" onSubmit={submit}>
      <Field label="Email"><input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required /></Field>
      <Field label={tab === "Sign in" ? "Password" : "Choose a password (min 8 characters)"}><input type="password" autoComplete={tab === "Sign in" ? "current-password" : "new-password"} value={pw} onChange={(e) => setPw(e.target.value)} required /></Field>
      {tab === "Sign in" && <Field label="Invite code (first sign-in of a new admin only)"><input type="text" value={code} onChange={(e) => setCode(e.target.value)} /></Field>}
      {msg && <Banner kind={msg.ok ? "ok" : "err"}>{msg.t}</Banner>}
      <button className="btn primary" disabled={busy}>{busy ? "Please wait…" : tab}</button>
    </form>
    <div className="muted-s">An account alone gives no access; admin rights need the owner's approval or a valid invite code. You stay signed in on this device.</div>
  </div>;
}

// ------------------------------------------------------------------ budget + preview
function BudgetTable({ tb }: { tb: ReturnType<typeof timeBudget> }) {
  return <><div className="card"><div className="grid" style={{ gridTemplateColumns: "repeat(2,1fr)" }}>
    <div><span className="muted">Playing</span><br /><b className="num">{fmtMin(tb.playing)} min</b></div><div><span className="muted">Half-time breaks</span><br /><b className="num">{fmtMin(tb.halftime)} min</b></div>
    <div><span className="muted">Match changeovers</span><br /><b className="num">{fmtMin(tb.breaks)} min</b></div><div><span className="muted">Buffer</span><br /><b className="num">{fmtMin(tb.buffer)} min</b></div></div>
    <div style={{ marginTop: ".5rem" }}>Total <b className="num lime">{fmtMin(tb.total)} min</b> of {fmtMin(tb.booking)} min booked · ends {fmtTime(tb.ends)}</div></div>
    {tb.fits ? <Banner kind="ok">✅ Fits the booking ({fmtMin(tb.spare)} min spare).</Banner> : <Banner kind="err">⚠️ Exceeds the booking by {fmtMin(tb.overrun)} minutes. Shorten matches/breaks or extend the booking.</Banner>}</>;
}
const FxPreview = ({ fx, names }: { fx: Fixture[]; names: Record<string, string> }) => <div className="card">{fx.map((f) => <div className="ev" key={f.match_number}>
  <span className="muted" style={{ width: "3.2rem" }}>{f.match_stage === "final" ? "Final" : `#${f.match_number}`}</span><span>{f.home_team_id ? names[f.home_team_id] : "Rank 1"} vs {f.away_team_id ? names[f.away_team_id] : "Rank 2"}</span>
  <span className="muted" style={{ marginLeft: "auto" }}>{fmtTime(f.scheduled_start)}–{fmtTime(f.scheduled_end)}</span></div>)}</div>;

// ------------------------------------------------------------------ create tournament
interface Manual { name: string; captain: string; colour: string }
export function CreateTournament({ ds }: { ds: Dataset }) {
  const write = useWrite();
  const [name, setName] = useState(""), [date, setDate] = useState(todayIst()), [start, setStart] = useState("17:00"), [venue, setVenue] = useState(""), [booking, setBooking] = useState(210);
  const [fmt, setFmt] = useState("double_round_robin_final"), [final, setFinal] = useState(true), [half, setHalf] = useState(11), [ht, setHt] = useState(1.5), [gap, setGap] = useState(3);
  const [auto, setAuto] = useState(true), [bufIn, setBufIn] = useState(5), [budget, setBudget] = useState(120), [status, setStatus] = useState("upcoming");
  const [mode, setMode] = useState<"paste" | "manual">("paste"), [text, setText] = useState(""), [ov, setOv] = useState<Record<number, { name?: string; colour?: string; capPlays?: boolean }>>({});
  const [nTeams, setN] = useState(3), [manual, setManual] = useState<Manual[]>(DEFAULT_TEAMS.map(([n, c]) => ({ name: n, captain: "", colour: c })));
  const [errs, setErrs] = useState<string[]>([]), [warns, setWarns] = useState<string[]>([]), [busy, setBusy] = useState(false);

  const registry = useMemo(() => [...ds.players.values()].map((p) => ({ id: p.id, name: p.name, preferred_position: p.preferred_position })), [ds]);
  const parsed = useMemo(() => (mode === "paste" && text.trim() ? parseRoster(text, registry) : []), [mode, text, registry]);
  useEffect(() => setOv({}), [text]);
  const teams: (Omit<RosterTeam, "colour_name"> & { players: RosterTeam["players"] })[] = mode === "paste"
    ? parsed.map((t, i) => { const o = ov[i] ?? {}; const capPlays = o.capPlays ?? true; return { ...t, team_name: (o.name ?? t.team_name).trim(), primary_colour: o.colour ?? t.primary_colour, captain_is_playing: capPlays, players: capPlays ? t.players : t.players.filter((p) => !p.is_captain) }; })
    : manual.slice(0, nTeams).map((m) => ({ team_name: m.name.trim(), captain_name: m.captain.trim(), captain_is_playing: false, primary_colour: m.colour, secondary_colour: "#F4F7F2", players: [] }));

  const uniq = teams.length >= 2 && new Set(teams.map((t) => t.team_name.toLowerCase())).size === teams.length && teams.every((t) => t.team_name);
  const plan = useMemo(() => {
    if (!uniq) return null;
    const ids = teams.map((_, i) => String(i)), base: Timing = { start: combineIst(date, start), booking, half, halftime: ht, break: gap, buffer: 0 };
    const nl = generateFixtures(ids, base, fmt, false).length, buf = auto ? autoBuffer(base, nl, final) : bufIn, timing = { ...base, buffer: buf };
    return { timing, nl, buf, tb: timeBudget(timing, nl, final), fx: generateFixtures(ids, timing, fmt, final) };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [uniq, teams.length, date, start, booking, half, ht, gap, fmt, final, auto, bufIn]);

  async function create() {
    const e: string[] = plan ? [] : ["Add at least two uniquely named teams."];
    if (mode === "paste" && teams.length) e.push(...rosterProblems(teams as RosterTeam[]));
    const w: string[] = [];
    if (plan) { const v = validateSessionConfig(name, teams, plan.timing, plan.nl, final, budget); e.push(...v.errors); w.push(...v.warnings); }
    for (const t of teams) { const spent = t.players.reduce((a, p) => a + (p.price || 0), 0); if (spent > budget) e.push(`${t.team_name}: prices total ${spent}, over the ${budget} budget.`); }
    setErrs([...new Set(e)]); setWarns(w);
    if (e.length || !plan) return;
    setBusy(true);
    const p_teams = teams.map((t) => ({ team_name: t.team_name, captain_name: t.captain_name || null, captain_is_playing: t.captain_is_playing, primary_colour: t.primary_colour, secondary_colour: t.secondary_colour,
      players: t.players.map((p) => ({ name: p.name, player_id: p.player_id, price: p.price || 0, position: p.position, is_captain: p.is_captain })) }));
    const p_fixtures = plan.fx.map((f) => ({ match_number: f.match_number, match_stage: f.match_stage, home_idx: f.home_team_id == null ? null : Number(f.home_team_id), away_idx: f.away_team_id == null ? null : Number(f.away_team_id),
      scheduled_start: f.scheduled_start.toISOString(), scheduled_end: f.scheduled_end.toISOString() }));
    const p_session = { name: name.trim(), session_date: date, venue: venue.trim(), start_time: start, booking_duration: Math.round(booking), tournament_format: fmt, half_duration: half, halftime_duration: ht,
      match_break_duration: gap, buffer_duration: plan.buf, auction_budget: budget, final_required: final, status };
    await write(() => rpc("create_session_full", { p_session, p_teams, p_fixtures }), "Tournament created");
    setBusy(false);
  }

  return <Panel title="➕ Create a new tournament" open={!ds.sessions.size}><div className="stack">
    <Field label="Tournament name"><input type="text" placeholder="December Tournament" value={name} onChange={(e) => setName(e.target.value)} /></Field>
    <div className="two"><Field label="Date"><input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></Field><TimePicker label="Booking start" value={start} onChange={setStart} /></div>
    <div className="two"><Field label="Turf / venue"><input type="text" value={venue} onChange={(e) => setVenue(e.target.value)} /></Field><Field label="Booking length (min)"><Num value={booking} min={30} max={720} step={5} onChange={setBooking} /></Field></div>
    <h5>Format</h5>
    <Field label="Tournament format"><select value={fmt} onChange={(e) => setFmt(e.target.value)}>{Object.entries(FORMATS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</select></Field>
    <label className="check"><input type="checkbox" checked={final} onChange={(e) => setFinal(e.target.checked)} /> Play a final (top 2 after the league)</label>
    <div className="two"><Field label="Each half (min)"><Num value={half} min={1} max={45} step={0.5} onChange={setHalf} /></Field><Field label="Half-time (min)"><Num value={ht} min={0} max={30} step={0.5} onChange={setHt} /></Field>
      <Field label="Gap between matches (min)"><Num value={gap} min={0} max={30} step={0.5} onChange={setGap} /></Field><Field label="Buffer (min)"><Num value={bufIn} min={0} max={120} step={0.5} disabled={auto} onChange={setBufIn} /></Field></div>
    <label className="check"><input type="checkbox" checked={auto} onChange={(e) => setAuto(e.target.checked)} /> Fill the rest of the booking as buffer</label>
    <div className="two"><Field label="Auction budget per team"><Num value={budget} min={0} max={10000} onChange={setBudget} /></Field>
      <Field label="Status"><select value={status} onChange={(e) => setStatus(e.target.value)}>{SESSION_STATUSES.map((s) => <option key={s}>{s}</option>)}</select></Field></div>

    <h5>Teams & players</h5>
    <Tabs tabs={["Paste the team list", "Type team names only"]} value={mode === "paste" ? "Paste the team list" : "Type team names only"} onChange={(t) => setMode(t.startsWith("Paste") ? "paste" : "manual")} />
    {mode === "paste" ? <>
      <div className="muted-s">Paste like this — a line per team starting with “Team”, the colour after the dash, then players. <b>The first name is the captain</b> (team name = captain). Optional price after a name: “Kundan 66”.</div>
      <textarea rows={9} value={text} onChange={(e) => setText(e.target.value)} placeholder={"Team 1 - black\nRongeet\naishik\nbhaswar\n\nTeam 2 - red\nDimpy\ndeepak\n..."} aria-label="Team list" />
      {teams.map((t, i) => <div className="panel stack" key={i}>
        <div className="row"><div className="sp"><Field label="Team name"><input type="text" value={ov[i]?.name ?? parsed[i].team_name} onChange={(e) => setOv({ ...ov, [i]: { ...ov[i], name: e.target.value } })} /></Field></div>
          <div style={{ width: 70 }}><Field label="Shirt"><input type="color" value={t.primary_colour} onChange={(e) => setOv({ ...ov, [i]: { ...ov[i], colour: e.target.value } })} /></Field></div></div>
        <div>{parsed[i].players.map((p) => <span key={p.name} className={`pill ${p.matched ? "" : "gold"}`} style={{ margin: 2 }}>{p.is_captain ? "© " : ""}{p.name}{p.matched ? "" : " · new"}{p.price ? ` · ${p.price} cr` : ""}</span>)}</div>
        <label className="check"><input type="checkbox" checked={ov[i]?.capPlays ?? true} onChange={(e) => setOv({ ...ov, [i]: { ...ov[i], capPlays: e.target.checked } })} /> Captain also plays</label></div>)}
      {parsed.length > 0 && <div className="muted-s">“new” players are added to the player registry automatically; existing ones are matched by name (spelling/case tolerant).</div>}
    </> : <>
      <Field label="Number of teams"><Num value={nTeams} min={2} max={8} onChange={(n) => setN(Math.min(8, Math.max(2, Math.round(n))))} /></Field>
      {manual.slice(0, nTeams).map((m, i) => <div className="three" key={i}>
        <Field label={`Team ${i + 1} name`}><input type="text" value={m.name} onChange={(e) => setManual(manual.map((x, j) => j === i ? { ...x, name: e.target.value } : x))} /></Field>
        <Field label="Captain"><input type="text" value={m.captain} onChange={(e) => setManual(manual.map((x, j) => j === i ? { ...x, captain: e.target.value } : x))} /></Field>
        <Field label="Shirt"><input type="color" value={m.colour} onChange={(e) => setManual(manual.map((x, j) => j === i ? { ...x, colour: e.target.value } : x))} /></Field></div>)}
      <div className="muted-s">Add players afterwards in More → Auction & Squads (or use the paste option).</div></>}

    {plan ? <><h5>Schedule preview</h5><BudgetTable tb={plan.tb} /><FxPreview fx={plan.fx} names={Object.fromEntries(teams.map((t, i) => [String(i), t.team_name]))} /></> : <div className="muted-s">Add at least two uniquely named teams to see the schedule.</div>}
    {errs.map((x) => <Banner kind="err" key={x}>{x}</Banner>)}{warns.map((x) => <Banner kind="warn" key={x}>{x}</Banner>)}
    <button className="btn primary" disabled={busy} onClick={create}>{busy ? "Creating…" : "Create tournament"}</button>
  </div></Panel>;
}

// ------------------------------------------------------------------ manage session
export function ManageSession({ ds, s }: { ds: Dataset; s: Session }) {
  const write = useWrite();
  const locked = s.status === "completed";
  const [f, setF] = useState(() => ({ name: s.name, date: s.session_date, venue: s.venue, start: s.start_time.slice(0, 5), booking: Number(s.booking_duration), fmt: s.tournament_format, half: Number(s.half_duration), ht: Number(s.halftime_duration),
    brk: Number(s.match_break_duration), buf: Number(s.buffer_duration), budget: s.auction_budget, final: s.final_required, status: s.status, autobuf: false }));
  const set = (p: Partial<typeof f>) => setF((x) => ({ ...x, ...p }));
  const teams = ds.sessionTeams(s.id), matches = ds.sessionMatches(s.id);
  const timing = (): Timing => ({ start: combineIst(s.session_date, s.start_time), booking: Number(s.booking_duration), half: Number(s.half_duration), halftime: Number(s.halftime_duration), break: Number(s.match_break_duration), buffer: Number(s.buffer_duration) });
  const ids = teams.map((t) => t.id);
  const leagueN = ids.length >= 2 ? generateFixtures(ids, timing(), s.tournament_format, false).length : 0;
  const fx = ids.length >= 2 ? generateFixtures(ids, timing(), s.tournament_format, s.final_required) : [];
  const played = matches.some((m) => m.status !== "scheduled" || m.home_score != null);
  const [dup, setDup] = useState({ name: `${s.name} (copy)`, date: todayIst(), sq: false });

  async function save(e: FormEvent) {
    e.preventDefault();
    let buf = f.buf;
    if (f.autobuf) { const nl = ids.length >= 2 ? generateFixtures(ids, timing(), f.fmt, false).length : 0; buf = autoBuffer({ start: combineIst(f.date, f.start), booking: f.booking, half: f.half, halftime: f.ht, break: f.brk, buffer: 0 }, nl, f.final); }
    // Fixtures keep their own stored times, so a changed time/format/length must be re-applied to them.
    // Only done while nothing has been played; once results exist the fixtures stay untouched.
    const reschedule = !played && matches.length > 0 && ids.length >= 2;
    const newTiming: Timing = { start: combineIst(f.date, f.start), booking: Math.round(f.booking), half: f.half, halftime: f.ht, break: f.brk, buffer: buf };
    await write(async () => {
      await update("sessions", { id: s.id }, { name: f.name.trim(), session_date: f.date, venue: f.venue.trim(), start_time: f.start, booking_duration: Math.round(f.booking), tournament_format: f.fmt, half_duration: f.half,
        halftime_duration: f.ht, match_break_duration: f.brk, buffer_duration: buf, auction_budget: Math.round(f.budget), final_required: f.final, status: f.status });
      if (reschedule) await rpc("replace_fixtures", { p_session: s.id, p_matches: fixturesToPayload(generateFixtures(ids, newTiming, f.fmt, f.final)) });
    }, reschedule ? "Session saved and fixtures rescheduled"
      : played && (f.start !== s.start_time.slice(0, 5) || f.date !== s.session_date) ? "Saved. Matches already have results, so existing fixture times were not changed."
      : "Session saved");
  }
  return <div className="stack">
    {locked && <Banner kind="warn">This session is completed (read-only). Reopen it from Sessions to change anything.</Banner>}
    <form className="panel stack" onSubmit={save}><b>Session settings</b>
      <Field label="Name"><input type="text" value={f.name} onChange={(e) => set({ name: e.target.value })} /></Field>
      <div className="two"><Field label="Date"><input type="date" value={f.date} onChange={(e) => set({ date: e.target.value })} /></Field><Field label="Venue"><input type="text" value={f.venue} onChange={(e) => set({ venue: e.target.value })} /></Field></div>
      <div className="two"><TimePicker label="Booking start" value={f.start} onChange={(v) => set({ start: v })} /><Field label="Booking (min)"><Num value={f.booking} min={30} max={600} step={5} onChange={(n) => set({ booking: n })} /></Field></div>
      <Field label="Format"><select value={f.fmt} onChange={(e) => set({ fmt: e.target.value })}>{Object.entries(FORMATS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}</select></Field>
      <div className="two"><Field label="Half (min)"><Num value={f.half} min={1} max={45} step={0.5} onChange={(n) => set({ half: n })} /></Field><Field label="Half-time (min)"><Num value={f.ht} min={0} max={30} step={0.5} onChange={(n) => set({ ht: n })} /></Field>
        <Field label="Gap between matches (min)"><Num value={f.brk} min={0} max={30} step={0.5} onChange={(n) => set({ brk: n })} /></Field><Field label="Buffer (min)"><Num value={f.buf} min={0} max={120} step={0.5} onChange={(n) => set({ buf: n })} /></Field></div>
      <label className="check"><input type="checkbox" checked={f.autobuf} onChange={(e) => set({ autobuf: e.target.checked })} /> Set buffer to fill the rest of the booking</label>
      <div className="two"><Field label="Auction budget"><Num value={f.budget} min={0} max={10000} onChange={(n) => set({ budget: n })} /></Field>
        <Field label="Status"><select value={f.status} onChange={(e) => set({ status: e.target.value as Session["status"] })}>{SESSION_STATUSES.map((x) => <option key={x}>{x}</option>)}</select></Field></div>
      <label className="check"><input type="checkbox" checked={f.final} onChange={(e) => set({ final: e.target.checked })} /> Final required</label>
      <button className="btn primary" disabled={locked}>Save session</button></form>

    <h5>Teams</h5>
    {teams.map((t) => <TeamForm key={t.id + t.team_name} t={t} locked={locked} />)}
    <h5>Fixtures & time budget</h5>
    {ids.length >= 2 && <><BudgetTable tb={timeBudget(timing(), leagueN, s.final_required)} /><FxPreview fx={fx} names={Object.fromEntries(teams.map((t) => [t.id, t.team_name]))} />
      {played ? <div className="muted-s">Fixtures already have results and can't be regenerated.</div>
        : <button className="btn primary" disabled={locked} onClick={() => write(() => rpc("replace_fixtures", { p_session: s.id, p_matches: fixturesToPayload(fx) }), `${fx.length} fixtures saved`)}>{matches.length ? "Regenerate fixtures" : "Generate fixtures"}</button>}</>}
    <Panel title="Duplicate as template"><div className="stack"><div className="muted-s">Copies settings, teams and (optionally) squads. Scores, fixtures and statistics are never copied.</div>
      <Field label="New session name"><input type="text" value={dup.name} onChange={(e) => setDup({ ...dup, name: e.target.value })} /></Field><Field label="New date"><input type="date" value={dup.date} onChange={(e) => setDup({ ...dup, date: e.target.value })} /></Field>
      <label className="check"><input type="checkbox" checked={dup.sq} onChange={(e) => setDup({ ...dup, sq: e.target.checked })} /> Copy squads and auction prices</label>
      <button className="btn" onClick={() => write(() => rpc("duplicate_session", { p_source: s.id, p_name: dup.name.trim(), p_date: dup.date, p_copy_squads: dup.sq }), "Session duplicated")}>Duplicate</button></div></Panel>
  </div>;
}

function TeamForm({ t, locked }: { t: Dataset["teams"] extends Map<string, infer T> ? T : never; locked: boolean }) {
  const write = useWrite();
  const [v, setV] = useState({ name: t.team_name, cap: t.captain_name ?? "", p1: t.primary_colour, p2: t.secondary_colour, play: !!t.captain_is_playing });
  return <Panel title={t.team_name}><div className="stack">
    <div className="two"><Field label="Team name"><input type="text" value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} /></Field><Field label="Captain"><input type="text" value={v.cap} onChange={(e) => setV({ ...v, cap: e.target.value })} /></Field></div>
    <div className="three"><Field label="Primary"><input type="color" value={v.p1} onChange={(e) => setV({ ...v, p1: e.target.value })} /></Field><Field label="Secondary"><input type="color" value={v.p2} onChange={(e) => setV({ ...v, p2: e.target.value })} /></Field>
      <label className="check"><input type="checkbox" checked={v.play} onChange={(e) => setV({ ...v, play: e.target.checked })} /> Captain plays</label></div>
    <button className="btn" disabled={locked} onClick={() => write(() => update("teams", { id: t.id }, { team_name: v.name.trim(), captain_name: v.cap.trim() || null, primary_colour: v.p1, secondary_colour: v.p2, captain_is_playing: v.play }), "Team saved")}>Save team</button></div></Panel>;
}

// ------------------------------------------------------------------ players
function PlayersAdmin({ ds }: { ds: Dataset }) {
  const write = useWrite();
  const [bulk, setBulk] = useState(""), [one, setOne] = useState({ name: "", nick: "", pos: "", jn: -1, img: "" }), [pid, setPid] = useState("");
  const list = [...ds.players.values()].sort((a, b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()));
  const p = ds.players.get(pid || list[0]?.id || "");
  return <div className="stack">
    <Panel title="➕ Add many players at once"><div className="stack"><div className="muted-s">One name per line. Add “, GK” to mark a goalkeeper. Names already in the registry are skipped.</div>
      <textarea rows={5} value={bulk} onChange={(e) => setBulk(e.target.value)} placeholder={"Amandeep\nRohit, GK"} aria-label="Players" />
      <button className="btn primary" onClick={async () => {
        const have = new Set([...ds.players.values()].map((x) => x.name.trim().toLowerCase())), seen = new Set<string>(), rows: object[] = [];
        for (const line of bulk.split(/\r?\n/)) { const [nm, pos] = line.split(",").map((x) => x.trim()); if (nm && !have.has(nm.toLowerCase()) && !seen.has(nm.toLowerCase())) { seen.add(nm.toLowerCase()); rows.push({ name: nm, preferred_position: (pos ?? "").toUpperCase() === "GK" ? "GK" : null }); } }
        if (!rows.length) return write(async () => { throw new Error("Nothing new to add."); }, "");
        if (await write(() => insert("players", rows), `${rows.length} player(s) added`)) setBulk("");
      }}>Add players</button></div></Panel>
    <Panel title="➕ Add one player (full details)"><div className="stack">
      <div className="two"><Field label="Name"><input type="text" value={one.name} onChange={(e) => setOne({ ...one, name: e.target.value })} /></Field><Field label="Nickname"><input type="text" value={one.nick} onChange={(e) => setOne({ ...one, nick: e.target.value })} /></Field>
        <Field label="Preferred position"><select value={one.pos} onChange={(e) => setOne({ ...one, pos: e.target.value })}>{POSITIONS.map((x) => <option key={x}>{x}</option>)}</select></Field>
        <Field label="Jersey number (-1 = none)"><Num value={one.jn} min={-1} max={99} onChange={(n) => setOne({ ...one, jn: Math.round(n) })} /></Field></div>
      <Field label="Profile picture URL (optional)"><input type="url" value={one.img} onChange={(e) => setOne({ ...one, img: e.target.value })} /></Field>
      <button className="btn primary" onClick={async () => { if (!one.name.trim()) return write(async () => { throw new Error("Name is required."); }, "");
        if (await write(() => insert("players", { name: one.name.trim(), nickname: one.nick.trim() || null, preferred_position: one.pos || null, jersey_number: one.jn < 0 ? null : one.jn, profile_image_url: one.img.trim() || null }), "Player added")) setOne({ name: "", nick: "", pos: "", jn: -1, img: "" }); }}>Add player</button></div></Panel>
    {p && <><h5>Edit player</h5><select aria-label="Edit player" value={p.id} onChange={(e) => setPid(e.target.value)}>{list.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</select><PlayerForm key={p.id} p={p} /></>}
    <div className="muted-s">Players are never deleted — mark them inactive instead, so career history stays intact.</div>
  </div>;
}
function PlayerForm({ p }: { p: Dataset["players"] extends Map<string, infer T> ? T : never }) {
  const write = useWrite();
  const [v, setV] = useState({ name: p.name, nick: p.nickname ?? "", pos: p.preferred_position ?? "", jn: p.jersey_number ?? -1, img: p.profile_image_url ?? "", active: p.is_active !== false });
  return <div className="panel stack"><div className="two"><Field label="Name"><input type="text" value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} /></Field><Field label="Nickname"><input type="text" value={v.nick} onChange={(e) => setV({ ...v, nick: e.target.value })} /></Field>
    <Field label="Position"><select value={v.pos} onChange={(e) => setV({ ...v, pos: e.target.value })}>{POSITIONS.map((x) => <option key={x}>{x}</option>)}</select></Field><Field label="Jersey (-1 = none)"><Num value={v.jn} min={-1} max={99} onChange={(n) => setV({ ...v, jn: Math.round(n) })} /></Field></div>
    <Field label="Profile picture URL"><input type="url" value={v.img} onChange={(e) => setV({ ...v, img: e.target.value })} /></Field>
    <label className="check"><input type="checkbox" checked={v.active} onChange={(e) => setV({ ...v, active: e.target.checked })} /> Active</label>
    <button className="btn primary" onClick={() => write(() => update("players", { id: p.id }, { name: v.name.trim(), nickname: v.nick.trim() || null, preferred_position: v.pos || null, jersey_number: v.jn < 0 ? null : v.jn, profile_image_url: v.img.trim() || null, is_active: v.active }), "Player saved")}>Save player</button></div>;
}

// ------------------------------------------------------------------ admins
function AdminsTab() {
  const { email: me } = useAuth(), write = useWrite();
  const admins = useQuery({ queryKey: ["admins"], queryFn: async () => (await supabase.from("admins").select("*").order("created_at")).data ?? [] });
  const allow = useQuery({ queryKey: ["allowlist"], queryFn: async () => (await supabase.from("admin_allowlist").select("*").order("email")).data ?? [] });
  const [em, setEm] = useState(""), [days, setDays] = useState(7), [note, setNote] = useState(""), [link, setLink] = useState("");
  const refetch = () => { admins.refetch(); allow.refetch(); };
  const allowed = (allow.data ?? []).map((a: any) => a.email as string);
  return <div className="stack"><Section title="Admins" sub="who can edit" />
    {(admins.data ?? []).map((a: any) => <div className="row" key={a.user_id}><div className="n entry-name sp">{a.email || a.user_id}</div>
      {(a.email ?? "").toLowerCase() !== (me ?? "").toLowerCase() && <button className="btn sm danger" onClick={async () => { if (await write(() => remove("admins", { user_id: a.user_id }), "Admin removed")) refetch(); }}>Remove</button>}</div>)}
    <h5>Add a permanent admin by email</h5>
    <div className="muted-s">No link or code needed and it never expires: this person becomes an admin as soon as they create an account with this exact email, confirm it, and sign in. Remove the email below to stop that.</div>
    <div className="row"><div className="sp"><input type="email" placeholder="friend@gmail.com" aria-label="Email address" value={em} onChange={(e) => setEm(e.target.value)} /></div>
      <button className="btn sm primary" onClick={async () => { const x = em.trim().toLowerCase();
        if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(x)) return write(async () => { throw new Error("Enter a valid email address."); }, "");
        if (allowed.includes(x)) return write(async () => { throw new Error("That email is already on the list."); }, "");
        if (await write(() => insert("admin_allowlist", { email: x }), `${x} will be an admin when they sign in`)) { setEm(""); refetch(); } }}>Add</button></div>
    {allowed.map((x) => <div className="row" key={x}><div className="sp entry-name">{x} <span className="muted">· pre-approved</span></div><button className="btn sm" onClick={async () => { if (await write(() => remove("admin_allowlist", { email: x }), "Removed from the pre-approved list")) refetch(); }}>Remove</button></div>)}
    <h5>Or invite with a one-time link</h5>
    <div className="muted-s">Creates a single-use link, valid for the chosen days. Send it to the person; they create an account from it, confirm their email, then sign in.</div>
    <div className="two"><Field label="Valid for (days)"><Num value={days} min={1} max={30} onChange={(n) => setDays(Math.round(n))} /></Field><Field label="Note (who is it for?)"><input type="text" value={note} onChange={(e) => setNote(e.target.value)} /></Field></div>
    <button className="btn primary" onClick={async () => { try { const { data, error } = await supabase.rpc("create_admin_invite", { p_days: days, p_note: note || null }); if (error) throw error; setLink(`${location.origin}/admin?invite=${data}`); } catch (e: any) { write(async () => { throw new Error(e.message); }, ""); } }}>Create invite link</button>
    {link && <><Banner kind="ok">Copy this link now — it is shown only once:</Banner><input readOnly value={link} onFocus={(e) => e.target.select()} aria-label="Invite link" /></>}
  </div>;
}

// ------------------------------------------------------------------ export / audit
const csv = (rows: Record<string, unknown>[]) => { if (!rows.length) return ""; const cols = Object.keys(rows[0]); const q = (v: unknown) => { const s = v == null ? "" : String(v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; }; return [cols.join(","), ...rows.map((r) => cols.map((c) => q(r[c])).join(","))].join("\n"); };
function download(name: string, body: string, type: string) { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([body], { type })); a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000); }

function ExportTab({ ds, snap }: { ds: Dataset; snap: Snapshot }) {
  const tn = (id: string | null) => (id ? ds.teams.get(id)?.team_name ?? "" : "");
  const sets: Record<string, Record<string, unknown>[]> = {
    Players: [...ds.players.values()].map((p) => ({ name: p.name, nickname: p.nickname, position: p.preferred_position, jersey: p.jersey_number, active: p.is_active })),
    Sessions: [...ds.sessions.values()].map((s) => ({ name: s.name, date: s.session_date, venue: s.venue, status: s.status, format: s.tournament_format, budget: s.auction_budget })),
    Squads: ds.squads.map((q) => ({ session: ds.sessions.get(q.session_id)?.name, team: tn(q.team_id), player: ds.name(q.player_id), price: q.auction_price, position: q.assigned_position, captain: q.is_captain })),
    Matches: [...ds.matches.values()].map((m) => ({ session: ds.sessions.get(m.session_id)?.name, number: m.match_number, stage: m.match_stage, home: tn(m.home_team_id), away: tn(m.away_team_id), status: m.status, home_score: m.home_score, away_score: m.away_score, home_pens: m.home_penalty_score, away_pens: m.away_penalty_score, start: m.scheduled_start })),
    "Player stats": ds.stats.map((x) => { const m = ds.matches.get(x.match_id); return { session: m && ds.sessions.get(m.session_id)?.name, match: m?.match_number, team: tn(x.team_id), player: ds.name(x.player_id), goals: x.goals, assists: x.assists, yellow: x.yellow_cards, red: x.red_cards, clean_sheet: x.clean_sheet, goalkeeper: x.is_goalkeeper }; }),
  };
  return <div className="stack"><div className="muted-s">Downloads reflect the live database.</div>
    {Object.entries(sets).map(([k, rows]) => <button className="btn" key={k} disabled={!rows.length} onClick={() => download(`${k.toLowerCase().replace(" ", "_")}.csv`, csv(rows), "text/csv")}>⬇ {k} (CSV)</button>)}
    <button className="btn primary" onClick={() => download(`turf_fc_backup_${todayIst()}.json`, JSON.stringify(snap, null, 2), "application/json")}>⬇ Complete backup (JSON)</button></div>;
}

function AuditTab() {
  const q = useQuery({ queryKey: ["audit"], queryFn: async () => { const { data, error } = await supabase.from("audit_logs").select("*").order("id", { ascending: false }).limit(150); if (error) throw error; return data ?? []; } });
  if (q.isPending) return <div className="spin" />;
  if (q.error) return <Banner kind="err">{(q.error as Error).message}</Banner>;
  if (!q.data?.length) return <div className="muted-s">No changes recorded yet.</div>;
  return <div className="stack">{q.data.map((r: any) => <Panel key={r.id} title={`${String(r.timestamp).slice(0, 19).replace("T", " ")} · ${r.action} ${r.table_name} · ${r.administrator_email || (r.administrator_id ? String(r.administrator_id).slice(0, 8) : "system")}`}>
    <pre style={{ whiteSpace: "pre-wrap", fontSize: ".75rem", overflowX: "auto" }}>{JSON.stringify({ record: r.affected_record, before: r.previous_value, after: r.updated_value }, null, 2)}</pre></Panel>)}</div>;
}

// ------------------------------------------------------------------ page
export default function Admin() {
  const { isAdmin, ready, email, signOut } = useAuth(), write = useWrite();
  const [tab, setTab] = useState("Sessions"), [sid, setSid] = useState(""), [minA, setMinA] = useState<number | null>(null);
  return <Data refresh={false}>{(ds, snap) => {
    if (!ready) return <div className="spin" />;
    if (!isAdmin) return <Login />;
    const feat = featuredSession(ds), id = sid && ds.sessions.has(sid) ? sid : feat?.id ?? "", s = ds.sessions.get(id);
    const cur = Number(setting(snap, "min_appearances", 3));
    return <div className="stack">
      <div className="row"><div className="banner ok sp" style={{ margin: 0 }}>Signed in as <b>{email}</b></div><button className="btn sm" onClick={signOut}>Sign out</button></div>
      <Tabs tabs={["Sessions", "Players", "Admins", "Settings", "Export", "Audit", "Backup"]} value={tab} onChange={setTab} />
      {tab === "Sessions" && <><CreateTournament ds={ds} />{s && <><SessionPicker ds={ds} value={id} onChange={setSid} includeCancelled /><ManageSession key={s.id} ds={ds} s={s} /></>}</>}
      {tab === "Players" && <PlayersAdmin ds={ds} />}
      {tab === "Admins" && <AdminsTab />}
      {tab === "Settings" && <div className="stack"><Field label="Minimum appearances for rate-based leaderboards"><Num value={minA ?? cur} min={0} max={50} onChange={(n) => setMinA(Math.round(n))} /></Field>
        <button className="btn primary" onClick={() => write(() => upsert("app_settings", { key: "min_appearances", value: minA ?? cur }, "key"), "Setting saved")}>Save setting</button>
        <div className="muted-s">Timezone: Asia/Kolkata. Data updates live for everyone as soon as it's saved.</div></div>}
      {tab === "Export" && <ExportTab ds={ds} snap={snap} />}
      {tab === "Audit" && <AuditTab />}
      {tab === "Backup" && <div className="stack"><b>Backups</b><div className="muted-s">1. Use the <b>Export</b> tab for CSV and JSON snapshots after every session.<br />2. Run <code>scripts/backup.py</code> (needs the database connection string, kept outside GitHub) for a full SQL dump.<br />3. Supabase's own daily backups are a bonus, not the only copy.</div></div>}
    </div>;
  }}</Data>;
}
