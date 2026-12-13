import type { Team } from "../domain/types";

export const initials = (name: string) => {
  let n = name.trim();
  if (n.toLowerCase().startsWith("team ")) n = n.slice(5);
  const parts = n.split(/\s+/);
  return parts.length >= 2 ? (parts[0][0] + parts[1][0]).toUpperCase() : n.slice(0, 3).toUpperCase() || "?";
};
const lum = (hex: string) => {
  const h = hex.replace("#", "");
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const FONT = "Barlow Condensed,Oswald,Impact,sans-serif";

export function Crest({ team, size = 44 }: { team?: Pick<Team, "team_name" | "primary_colour" | "secondary_colour"> | null; size?: number }) {
  if (!team) return (
    <svg className="crest" width={size} height={Math.floor((size * 56) / 48)} viewBox="0 0 48 56"><path d="M24 2l20 6v18c0 14-9 24-20 28C13 50 4 40 4 26V8z" fill="#1B2E24" stroke="#94A39A" strokeDasharray="3 3" strokeWidth="2" />
      <text x="24" y="36" textAnchor="middle" fontFamily={FONT} fontWeight="800" fontSize="22" fill="#94A39A">?</text></svg>);
  const p = team.primary_colour || "#C5F43D", s = team.secondary_colour || "#090F0C";
  return (
    <svg className="crest" width={size} height={Math.floor((size * 56) / 48)} viewBox="0 0 48 56" role="img" aria-label={`${team.team_name} crest`}>
      <path d="M24 2l20 6v18c0 14-9 24-20 28C13 50 4 40 4 26V8z" fill={p} stroke={s} strokeWidth="3" /><path d="M24 2l20 6v8H4V8z" fill={s} fillOpacity=".28" />
      <text x="24" y="37" textAnchor="middle" fontFamily={FONT} fontWeight="800" fontSize="19" letterSpacing="1" fill={lum(p) > 0.55 ? "#0b1408" : "#F4F7F2"}>{initials(team.team_name)}</text>
    </svg>);
}

export function Jersey({ team, label = "", size = 38 }: { team?: Pick<Team, "primary_colour" | "secondary_colour"> | null; label?: string | number; size?: number }) {
  const p = team?.primary_colour || "#22C55E", s = team?.secondary_colour || "#090F0C";
  return (
    <svg className="crest" width={size} height={size} viewBox="0 0 48 48"><path d="M16 4L4 10l4 11 6-2v25h20V19l6 2 4-11L32 4c-1 4-4 6-8 6s-7-2-8-6z" fill={p} stroke={s} strokeWidth="2.2" strokeLinejoin="round" />
      <text x="24" y="33" textAnchor="middle" fontFamily={FONT} fontWeight="800" fontSize="15" fill={lum(p) > 0.55 ? "#0b1408" : "#F4F7F2"}>{String(label).slice(0, 3)}</text></svg>);
}
