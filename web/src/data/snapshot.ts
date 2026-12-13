import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo } from "react";
import { Dataset } from "../domain/stats";
import type { Snapshot } from "../domain/types";
import { friendly } from "../lib/errors";
import { supabase } from "../lib/supabase";

const TABLES = ["players", "sessions", "teams", "squads", "matches", "player_match_stats", "session_results", "app_settings"] as const;
const ORDER: Record<string, string> = { session_results: "session_id", app_settings: "key" };
const PAGE = 1000, CACHE_KEY = "turf-fc-snapshot-v1";

async function fetchTable(t: string): Promise<any[]> {
  const rows: any[] = [];
  for (let start = 0; ; start += PAGE) {
    const { data, error } = await supabase.from(t).select("*").order(ORDER[t] ?? "id").range(start, start + PAGE - 1);
    if (error) throw friendly(error);
    rows.push(...(data ?? []));
    if ((data?.length ?? 0) < PAGE) return rows;
  }
}

export async function fetchSnapshot(): Promise<Snapshot> {
  const parts = await Promise.all(TABLES.map(fetchTable));
  const snap = Object.fromEntries(TABLES.map((t, i) => [t, parts[i]])) as unknown as Snapshot;
  snap.fetched_at = new Date().toISOString();
  try { localStorage.setItem(CACHE_KEY, JSON.stringify(snap)); } catch { /* storage full or blocked: caching is optional */ }
  return snap;
}

function cached(): Snapshot | undefined {
  try { const s = localStorage.getItem(CACHE_KEY); return s ? (JSON.parse(s) as Snapshot) : undefined; } catch { return undefined; }
}

/** Last snapshot is shown instantly from the device cache, then refreshed in the background. */
export function useSnapshot() {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["snapshot"], queryFn: fetchSnapshot, initialData: cached, initialDataUpdatedAt: 0, refetchInterval: 60_000, refetchIntervalInBackground: false,
  });
  // Realtime: any change by anyone refreshes everyone within a moment (debounced so a bulk save causes one refetch).
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const bump = () => { clearTimeout(timer); timer = setTimeout(() => qc.invalidateQueries({ queryKey: ["snapshot"] }), 250); };
    let ch = supabase.channel("turf-fc-live");
    for (const t of TABLES) ch = ch.on("postgres_changes", { event: "*", schema: "public", table: t }, bump);
    ch.subscribe();
    return () => { clearTimeout(timer); supabase.removeChannel(ch); };
  }, [qc]);
  const ds = useMemo(() => (q.data ? new Dataset(q.data) : null), [q.data]);
  return { snap: q.data, ds, loading: q.isPending && !q.data, error: q.error as Error | null, fetching: q.isFetching, refetch: () => q.refetch() };
}

export function setting<T>(snap: Snapshot | undefined, key: string, fallback: T): T {
  const r = snap?.app_settings.find((s) => s.key === key);
  return (r?.value as T) ?? fallback;
}
