import { isConfigured } from "./supabase";

export function isConfiguredNotice() {
  if (isConfigured) return null;
  return <div className="banner warn"><b>Database not configured.</b> Set <code>VITE_SUPABASE_URL</code> and <code>VITE_SUPABASE_ANON_KEY</code> (see web/.env.example) and rebuild.</div>;
}
