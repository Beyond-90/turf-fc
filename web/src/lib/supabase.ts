import { createClient } from "@supabase/supabase-js";

const url = import.meta.env.VITE_SUPABASE_URL as string | undefined;
const key = import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined;

export const isConfigured = Boolean(url && key && !key.includes("service_role"));

/** Browser client: anon key + the signed-in user's JWT. All writes are enforced by Row Level Security on the server.
 *  The session is persisted in localStorage and refreshed automatically, so admins stay signed in across reloads. */
export const supabase = createClient(url ?? "http://localhost:54321", key ?? "missing", {
  auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: false, storageKey: "turf-fc-auth" },
  realtime: { params: { eventsPerSecond: 5 } },
});
