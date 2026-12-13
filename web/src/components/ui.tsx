import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { Icon } from "./Icons";

export const Section = ({ title, sub }: { title: string; sub?: string }) => <div className="sh"><h2>{title}</h2><span className="sub">{sub}</span></div>;
export const Pill = ({ children, kind = "" }: { children: ReactNode; kind?: string }) => <span className={`pill ${kind}`}>{children}</span>;
export const Banner = ({ children, kind = "" }: { children: ReactNode; kind?: "" | "warn" | "err" | "ok" }) => <div className={`banner ${kind}`}>{children}</div>;
export const Tile = ({ v, l, lime }: { v: ReactNode; l: string; lime?: boolean }) => <div className="tile"><div className={`v num${lime ? " lime" : ""}`}>{v}</div><div className="l">{l}</div></div>;
export const Tiles = ({ items, cls = "" }: { items: [ReactNode, string, boolean?][]; cls?: string }) => <div className={`grid ${cls}`}>{items.map(([v, l, lime], i) => <Tile key={i} v={v} l={l} lime={lime} />)}</div>;
export const Empty = ({ title, text }: { title: string; text: string }) =>
  <div className="card" style={{ textAlign: "center", padding: "1.4rem" }}><div className="brand" style={{ fontSize: "1.6rem" }}>{title}</div><div className="muted" style={{ marginTop: ".3rem" }}>{text}</div></div>;
export const FormDots = ({ form }: { form: string[] }) => form.length ? <span className="form">{form.map((x, i) => <i key={i} className={x}>{x}</i>)}</span> : <span className="muted">–</span>;

export function Skeleton() {
  return <div className="stack"><div className="skel" style={{ height: 190 }} /><div className="grid g3"><div className="skel" style={{ height: 76 }} /><div className="skel" style={{ height: 76 }} /><div className="skel" style={{ height: 76 }} /></div><div className="skel" style={{ height: 150 }} /></div>;
}

export function Stepper({ value, onChange, big = false, min = 0, label }: { value: number; onChange: (n: number) => void; big?: boolean; min?: number; label?: string }) {
  return (
    <div className={`stepper${big ? " big" : ""}`}>
      <button type="button" aria-label={`Decrease ${label ?? ""}`} onClick={() => onChange(Math.max(min, value - 1))}>−</button>
      <div className="v num" aria-live="polite">{value}</div>
      <button type="button" aria-label={`Increase ${label ?? ""}`} onClick={() => onChange(value + 1)}>+</button>
    </div>);
}

export function Tabs({ tabs, value, onChange }: { tabs: string[]; value: string; onChange: (t: string) => void }) {
  return <div className="tabs" role="tablist">{tabs.map((t) => <button key={t} role="tab" aria-selected={t === value} className={t === value ? "on" : ""} onClick={() => onChange(t)}>{t}</button>)}</div>;
}

export const Field = ({ label, children }: { label: string; children: ReactNode }) => <div className="field"><label>{label}</label>{children}</div>;

export const Panel = ({ title, children, open = false }: { title: string; children: ReactNode; open?: boolean }) =>
  <details className="panel" open={open}><summary>{title}</summary>{children}</details>;

export function Refresh({ at, fetching, onClick }: { at?: string; fetching: boolean; onClick: () => void }) {
  const t = at ? new Date(at).toLocaleTimeString("en-US", { timeZone: "Asia/Kolkata", hour: "numeric", minute: "2-digit", second: "2-digit" }) : "—";
  return <div className="rbar"><span className="muted-s">{fetching ? <><span className="spin" /> Updating…</> : <>Updated {t} IST · live</>}</span><button className="btn sm" onClick={onClick}>⟳ Refresh</button></div>;
}

// ---- toasts
type Toast = { id: number; text: string; kind: "ok" | "err" };
const ToastCtx = createContext<(text: string, kind?: "ok" | "err") => void>(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }: { children: ReactNode }) {
  const [t, setT] = useState<Toast | null>(null);
  const push = useCallback((text: string, kind: "ok" | "err" = "ok") => setT({ id: Date.now(), text, kind }), []);
  useEffect(() => { if (!t) return; const h = setTimeout(() => setT(null), t.kind === "err" ? 6000 : 2600); return () => clearTimeout(h); }, [t]);
  return <ToastCtx.Provider value={push}>{children}{t && <div className={`toast ${t.kind}`} role="status" key={t.id}>{t.kind === "ok" ? "✅ " : ""}{t.text}</div>}</ToastCtx.Provider>;
}

/** Run an async write, toast the outcome, return success. */
export function useWrite() {
  const toast = useToast();
  return useCallback(async (fn: () => Promise<unknown>, ok: string): Promise<boolean> => {
    try { await fn(); toast(ok, "ok"); return true; }
    catch (e: any) { toast(e.kind === "conflict" ? `⚠️ Conflict — nothing was saved. ${e.message}` : `❌ Not saved. ${e.message}`, "err"); return false; }
  }, [toast]);
}

export const NAV = [["home", "Home", "/"], ["matches", "Matches", "/matches"], ["sessions", "Sessions", "/sessions"], ["players", "Players", "/players"], ["leaders", "Leaders", "/leaders"], ["more", "More", "/more"]] as const;
export { Icon };
