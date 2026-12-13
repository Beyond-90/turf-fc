export class AppError extends Error { kind: "conflict" | "auth" | "db" | "network" = "db"; }

/** Turn raw Supabase/Postgres errors into messages a person can act on. */
export function friendly(err: any): AppError {
  const msg: string = err?.message ?? String(err);
  const code: string | undefined = err?.code;
  const e = new AppError(msg);
  if (msg.includes("CONFLICT")) { e.kind = "conflict"; e.message = msg.split("CONFLICT:").pop()!.trim(); return e; }
  if (code === "42501" || /not authori[sz]ed|row-level security|permission denied/i.test(msg)) { e.kind = "auth"; e.message = "You do not have permission to do that. Sign in as an administrator."; return e; }
  if (code === "23505") { e.message = "That already exists (duplicate). A player can only be in one squad per session, and names must be unique."; return e; }
  if (code === "23503") { e.message = "That record is still referenced by other data (for example squad players with recorded match statistics)."; return e; }
  if (/failed to fetch|network|timeout|load failed/i.test(msg)) { e.kind = "network"; e.message = "Cannot reach the database right now. Check your connection and try again; nothing was saved."; return e; }
  if (["P0001", "23514", "23502", "22P02", "22007"].includes(code ?? "")) return e;
  e.message = `Database error: ${msg}`;
  return e;
}
