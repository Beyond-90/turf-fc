/** Parse a pasted team list into teams + players, matched against the existing player registry. First name under a header is the captain. */
import type { Player } from "./types";

export const COLOURS: Record<string, [string, string]> = {
  black: ["#111827", "#F4F7F2"], white: ["#F4F7F2", "#111827"], red: ["#EF4444", "#F4F7F2"], blue: ["#3B82F6", "#F4F7F2"], green: ["#22C55E", "#F4F7F2"],
  yellow: ["#FACC15", "#111827"], orange: ["#F97316", "#F4F7F2"], purple: ["#A855F7", "#F4F7F2"], pink: ["#EC4899", "#F4F7F2"], grey: ["#6B7280", "#F4F7F2"],
  gray: ["#6B7280", "#F4F7F2"], sky: ["#38BDF8", "#111827"], maroon: ["#7F1D1D", "#F4F7F2"], navy: ["#1E3A8A", "#F4F7F2"], lime: ["#C5F43D", "#111827"],
};
const FALLBACK: [string, string][] = [["#C5F43D", "#111827"], ["#38BDF8", "#111827"], ["#F97316", "#F4F7F2"], ["#A855F7", "#F4F7F2"]];
const NOISE = new Set(["gk", "goalkeeper", "keeper", "friend", "2nd", "(c)", "c"]);
const HEADER = /^\s*team\b\s*[\w]*\s*[-–—:]*\s*(.*)$/i;
const PRICE = /^(?<n>.*?[A-Za-z].*?)[\s,:\-–]*\(?(?<p>\d{1,4})\)?\s*$/;
const BULLET = /^\s*(?:[-•*]|\d+[.)])\s+/;

const norm = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}_\s]/gu, " ").replace(/\s+/g, " ").trim();
const core = (s: string) => norm(s).split(" ").filter((w) => w && !NOISE.has(w)).join(" ");

/** Port of Python difflib.SequenceMatcher.ratio() (Ratcliff/Obershelp) so spelling matches behave identically. */
function ratio(a: string, b: string): number {
  const matches = (alo: number, ahi: number, blo: number, bhi: number): number => {
    let bi = -1, bj = -1, best = 0;
    let prev = new Map<number, number>();
    for (let i = alo; i < ahi; i++) {
      const cur = new Map<number, number>();
      for (let j = blo; j < bhi; j++) {
        if (a[i] !== b[j]) continue;
        const k = (prev.get(j - 1) ?? 0) + 1;
        cur.set(j, k);
        if (k > best) { best = k; bi = i - k + 1; bj = j - k + 1; }
      }
      prev = cur;
    }
    if (best === 0) return 0;
    return best + (bi > alo && bj > blo ? matches(alo, bi, blo, bj) : 0) + (bi + best < ahi && bj + best < bhi ? matches(bi + best, ahi, bj + best, bhi) : 0);
  };
  const t = a.length + b.length;
  return t === 0 ? 1 : (2 * matches(0, a.length, 0, b.length)) / t;
}

function closeMatch(word: string, possibilities: string[], cutoff = 0.82): string | null {
  let best: [number, string] | null = null;
  for (const x of possibilities) {
    const s = ratio(x, word);
    if (s < cutoff) continue;
    if (!best || s > best[0] || (s === best[0] && x > best[1])) best = [s, x];   // heapq.nlargest tie-break: larger string
  }
  return best ? best[1] : null;
}

/** Best registry match: exact -> ignoring noise words -> close spelling. null = a new player. */
export function matchPlayer<T extends Pick<Player, "id" | "name" | "preferred_position">>(name: string, registry: T[]): T | null {
  const n = norm(name), c = core(name);
  for (const p of registry) if (norm(p.name) === n) return p;
  for (const p of registry) if (c && core(p.name) === c) return p;
  const cores = new Map<string, T>();
  for (const p of registry) { const k = core(p.name); if (k) cores.set(k, p); }
  const close = c ? closeMatch(c, [...cores.keys()]) : null;
  return close ? cores.get(close)! : null;
}

const title = (s: string) => s.toLowerCase().replace(/(^|[^\p{L}])(\p{L})/gu, (_m, a, b) => a + b.toUpperCase());

export interface RosterPlayer { input: string; name: string; player_id: string | null; matched: boolean; position: string | null; is_captain: boolean; price: number }
export interface RosterTeam { colour_name: string; primary_colour: string; secondary_colour: string; team_name: string; captain_name: string; captain_is_playing: boolean; players: RosterPlayer[] }

export function parseRoster(text: string, registry: Pick<Player, "id" | "name" | "preferred_position">[]): RosterTeam[] {
  const blocks: { colour_name: string; names: string[] }[] = [];
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) continue;
    const h = HEADER.exec(line);
    if (h && !BULLET.test(line)) blocks.push({ colour_name: h[1].trim().toLowerCase(), names: [] });
    else if (blocks.length) blocks[blocks.length - 1].names.push(line.replace(BULLET, "").trim());
  }
  const teams: RosterTeam[] = [];
  blocks.forEach((b, i) => {
    const [pc, sc] = COLOURS[b.colour_name.split(" ")[0] ?? ""] ?? FALLBACK[i % FALLBACK.length];
    const players: RosterPlayer[] = [], seen = new Set<string>();
    b.names.forEach((raw, j) => {
      let nm = raw, price = 0;
      const pm = PRICE.exec(nm);
      if (pm?.groups && !/\b\d+(st|nd|rd|th)\b\s*$/i.test(nm)) { nm = pm.groups.n.replace(/^[\s\-–,:(]+|[\s\-–,:(]+$/g, ""); price = parseInt(pm.groups.p, 10); }
      const isGk = /\b(gk|goalkeeper|keeper)\b/i.test(nm);
      const m = matchPlayer(nm, registry);
      const clean = m ? m.name : title(nm.split(/\s+/).filter((w) => !["gk", "goalkeeper", "keeper"].includes(w.toLowerCase().replace(/^\(|\)$/g, ""))).join(" ").trim());
      const key = m ? m.id : clean.toLowerCase();
      if (!clean || seen.has(key)) return;
      seen.add(key);
      players.push({ input: nm, name: clean, player_id: m ? m.id : null, matched: !!m, position: isGk ? "GK" : (m?.preferred_position ?? null), is_captain: j === 0, price });
    });
    if (!players.length) return;
    const cap = players[0].name;
    teams.push({ colour_name: b.colour_name, primary_colour: pc, secondary_colour: sc, team_name: `Team ${cap}`, captain_name: cap, captain_is_playing: true, players });
  });
  return teams;
}

export function rosterProblems(teams: RosterTeam[]): string[] {
  const errs: string[] = [], seen: Record<string, string> = {};
  if (teams.length < 2) errs.push("Found fewer than two teams. Start each team with a line like “Team 1 - black”.");
  const names = teams.map((t) => t.team_name.toLowerCase());
  if (new Set(names).size !== names.length) errs.push("Two teams ended up with the same name.");
  for (const t of teams) for (const p of t.players) {
    const k = p.player_id ?? p.name.toLowerCase();
    if (k in seen && seen[k] !== t.team_name) errs.push(`${p.name} is listed in both ${seen[k]} and ${t.team_name}.`);
    seen[k] = t.team_name;
  }
  return errs;
}
