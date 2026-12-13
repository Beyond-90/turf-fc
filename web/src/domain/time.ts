/** All display is Asia/Kolkata (fixed +05:30, no DST). The database stores timestamptz. */
export const IST = "Asia/Kolkata";
const MIN = 60_000;

export const parseTs = (v: string | null | undefined): Date | null => (v ? new Date(v) : null);

export function fmtTime(v: Date | string | null | undefined): string {
  if (!v) return "TBC";
  const d = typeof v === "string" ? new Date(v) : v;
  return d.toLocaleTimeString("en-US", { timeZone: IST, hour: "numeric", minute: "2-digit", hour12: true });
}

/** "2026-12-13" -> "13 Dec 2026" / "Sun 13 Dec 2026". Pure calendar maths, no timezone drift. */
export function fmtDate(v: string | null | undefined, long = false): string {
  if (!v) return "TBC";
  const [y, m, d] = v.slice(0, 10).split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-GB", {
    timeZone: "UTC", day: "numeric", month: "short", year: "numeric", ...(long ? { weekday: "short" } : {}),
  }).replace(/,/g, "");
}

export const yearOf = (v: string | null | undefined): number | null => (v ? Number(v.slice(0, 4)) : null);

/** Kick-off instant for a calendar date and "HH:MM[:SS]" wall-clock time in IST. */
export function combineIst(date: string, time: string): Date {
  const [h, m] = time.split(":");
  return new Date(`${date.slice(0, 10)}T${h.padStart(2, "0")}:${(m ?? "00").padStart(2, "0")}:00+05:30`);
}

export const addMinutes = (d: Date, mins: number): Date => new Date(d.getTime() + mins * MIN);
export const todayIst = (): string => new Date().toLocaleDateString("en-CA", { timeZone: IST });
export const fmtMin = (x: number): string => String(Number(x.toFixed(2)));

/** 12-hour picker <-> 24-hour "HH:MM" */
export function to24(hour12: number, minute: number, pm: boolean): string {
  const h = (hour12 % 12) + (pm ? 12 : 0);
  return `${String(h).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
}
export function from24(t: string): { hour: number; minute: number; pm: boolean } {
  const [h, m] = t.split(":").map(Number);
  return { hour: h % 12 || 12, minute: m, pm: h >= 12 };
}
