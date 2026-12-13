import { QueryClient } from "@tanstack/react-query";
import { friendly } from "./errors";
import { supabase } from "./supabase";

export const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 10_000, gcTime: 24 * 3600_000, retry: 1, refetchOnWindowFocus: true } } });
const refresh = () => queryClient.invalidateQueries({ queryKey: ["snapshot"] });

async function wrap<T>(p: PromiseLike<{ data: T; error: any }>): Promise<T> {
  let res;
  try { res = await p; } catch (e) { throw friendly(e); }
  if (res.error) throw friendly(res.error);
  refresh();
  return res.data;
}

export const rpc = <T = unknown>(name: string, args: Record<string, unknown> = {}) => wrap<T>(supabase.rpc(name, args) as any);
export const insert = (table: string, row: object | object[]) => wrap(supabase.from(table).insert(row as any));
export const upsert = (table: string, row: object, onConflict: string) => wrap(supabase.from(table).upsert(row as any, { onConflict }));
export const update = (table: string, match: Record<string, unknown>, values: object) => {
  let q = supabase.from(table).update(values as any);
  for (const [k, v] of Object.entries(match)) q = q.eq(k, v as any);
  return wrap(q);
};
export const remove = (table: string, match: Record<string, unknown>) => {
  let q = supabase.from(table).delete();
  for (const [k, v] of Object.entries(match)) q = q.eq(k, v as any);
  return wrap(q);
};
