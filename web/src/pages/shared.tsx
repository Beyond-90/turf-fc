import type { ReactNode } from "react";
import { useSnapshot } from "../data/snapshot";
import type { Dataset } from "../domain/stats";
import type { Session, Snapshot } from "../domain/types";
import { fmtDate, todayIst } from "../domain/time";
import { isConfiguredNotice } from "../lib/config";
import { Banner, Refresh, Skeleton } from "../components/ui";

export function featuredSession(ds: Dataset): Session | null {
  const ss = [...ds.sessions.values()];
  if (!ss.length) return null;
  const today = new Date(todayIst()).getTime(), t = (s: Session) => new Date(s.session_date).getTime();
  const ongoing = ss.filter((s) => s.status === "ongoing");
  if (ongoing.length) return ongoing.reduce((a, b) => (t(b) > t(a) ? b : a));
  const upcoming = ss.filter((s) => s.status === "upcoming").sort((a, b) => Math.abs(t(a) - today) - Math.abs(t(b) - today));
  if (upcoming.length) return upcoming[0];
  const drafts = ss.filter((s) => s.status === "draft");
  if (drafts.length) return drafts.reduce((a, b) => (t(b) > t(a) ? b : a));
  const done = ss.filter((s) => s.status === "completed");
  return (done.length ? done : ss).reduce((a, b) => (t(b) > t(a) ? b : a));
}

export const sessionLabel = (s: Session) => `${s.name} · ${fmtDate(s.session_date)}`;
export const sortedSessions = (ds: Dataset, includeCancelled = false) => {
  const all = [...ds.sessions.values()].sort((a, b) => (a.session_date < b.session_date ? 1 : a.session_date > b.session_date ? -1 : a.created_at < b.created_at ? 1 : -1));
  return includeCancelled ? all : all.filter((s) => s.status !== "cancelled").length ? all.filter((s) => s.status !== "cancelled") : all;
};

export function SessionPicker({ ds, value, onChange, includeCancelled = false }: { ds: Dataset; value: string; onChange: (id: string) => void; includeCancelled?: boolean }) {
  return <select aria-label="Session" value={value} onChange={(e) => onChange(e.target.value)}>{sortedSessions(ds, includeCancelled).map((s) => <option key={s.id} value={s.id}>{sessionLabel(s)}</option>)}</select>;
}

/** Wraps a page: skeleton on first load, clear error if the database is unreachable, refresh bar, then the content. */
export function Data({ children, refresh = true }: { children: (ds: Dataset, snap: Snapshot) => ReactNode; refresh?: boolean }) {
  const { ds, snap, loading, error, fetching, refetch } = useSnapshot();
  const cfg = isConfiguredNotice();
  if (cfg) return <>{cfg}</>;
  if (loading) return <Skeleton />;
  if (!ds || !snap) return <><Banner kind="err"><b>Can't reach the database.</b> {error?.message}<br />No data is shown rather than showing stale or temporary data.</Banner><button className="btn" onClick={refetch}>Try again</button></>;
  return <>
    {refresh && <Refresh at={snap.fetched_at} fetching={fetching} onClick={refetch} />}
    {error && <Banner kind="warn">Couldn't refresh just now — showing the last data we have. {error.message}</Banner>}
    {children(ds, snap)}
  </>;
}
