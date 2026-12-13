import type { Session } from "@supabase/supabase-js";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { queryClient } from "../lib/api";
import { friendly } from "../lib/errors";
import { supabase } from "../lib/supabase";

interface Auth {
  email: string | null; isAdmin: boolean; ready: boolean;
  signIn: (email: string, password: string, invite?: string) => Promise<void>;
  signUp: (email: string, password: string) => Promise<string>;
  signOut: () => Promise<void>;
}
const Ctx = createContext<Auth>(null as never);
export const useAuth = () => useContext(Ctx);

async function checkAdmin(session: Session | null): Promise<boolean> {
  if (!session) return false;
  const { data, error } = await supabase.rpc("is_admin");
  return !error && data === true;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [isAdmin, setAdmin] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let alive = true;
    const apply = async (s: Session | null) => {
      const ok = await checkAdmin(s);
      if (!alive) return;
      setSession(s); setAdmin(ok); setReady(true);
    };
    supabase.auth.getSession().then(({ data }) => apply(data.session));
    const { data: sub } = supabase.auth.onAuthStateChange((evt, s) => {
      if (evt === "TOKEN_REFRESHED" || evt === "SIGNED_OUT" || evt === "SIGNED_IN") setTimeout(() => apply(s), 0);   // avoid awaiting inside the callback
    });
    return () => { alive = false; sub.subscription.unsubscribe(); };
  }, []);

  const signIn = useCallback(async (email: string, password: string, invite?: string) => {
    const { data, error } = await supabase.auth.signInWithPassword({ email: email.trim(), password });
    if (error) throw new Error(/invalid|credentials/i.test(error.message) ? "Incorrect email or password." : friendly(error).message);
    let ok = await checkAdmin(data.session);
    if (!ok) {   // owner allow-list or a valid invite code turns this account into an admin
      const { error: e2 } = await supabase.rpc("claim_admin_access", { p_code: (invite ?? "").trim() || null });
      if (e2) { await supabase.auth.signOut(); throw new Error(e2.message || "This account is not an administrator."); }
      ok = await checkAdmin(data.session);
    }
    setSession(data.session); setAdmin(ok); setReady(true);
    queryClient.invalidateQueries({ queryKey: ["snapshot"] });
  }, []);

  const signUp = useCallback(async (email: string, password: string) => {
    const { data, error } = await supabase.auth.signUp({ email: email.trim(), password });
    if (error) throw friendly(error);
    return data.session ? "Account created. You can sign in now." : "Account created. Check your email and click the confirmation link, then come back and sign in with your invite code.";
  }, []);

  const signOut = useCallback(async () => { await supabase.auth.signOut(); setSession(null); setAdmin(false); }, []);

  const value = useMemo(() => ({ email: session?.user.email ?? null, isAdmin, ready, signIn, signUp, signOut }), [session, isAdmin, ready, signIn, signUp, signOut]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
