import type { ReactElement } from "react";

const S = (size: number, children: ReactElement | ReactElement[], extra: object = {}) =>
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" strokeLinecap="round" strokeLinejoin="round" {...extra}>{children}</svg>;

export function Icon({ kind, size = 22 }: { kind: string; size?: number }) {
  switch (kind) {
    case "trophy": return S(size, <><path d="M8 4h8v6a4 4 0 0 1-8 0V4z" fill="#F5C451" fillOpacity=".25" /><path d="M8 6H4v1a4 4 0 0 0 4 4M16 6h4v1a4 4 0 0 1-4 4M12 14v4M8 21h8M9.5 18h5" /></>, { stroke: "#F5C451", strokeWidth: 1.8 });
    case "ball": return S(size, <><circle cx="12" cy="12" r="9.5" /><path d="M12 7.5l3.8 2.8-1.4 4.4H9.6L8.2 10.3z" fill="#F4F7F2" /><path d="M12 7.5V2.6M15.8 10.3l4.6-1.5M14.4 14.7l2.9 3.9M9.6 14.7l-2.9 3.9M8.2 10.3L3.6 8.8" /></>, { stroke: "#F4F7F2", strokeWidth: 1.6 });
    case "boot": return S(size, <><path d="M3 15l1-9h4l1 3 7 2c3 .8 5 2 5 4v1H3z" fill="#C5F43D" fillOpacity=".2" /><path d="M7 19v-3M11 19v-3M15 19v-3" /></>, { stroke: "#C5F43D", strokeWidth: 1.7 });
    case "assist": return S(size, <><circle cx="6" cy="17" r="2.5" /><circle cx="18" cy="7" r="2.5" /><path d="M8 15.5C11 13 13 11 15.8 8.6M14 7.2l2.2 0 0 2.2" /></>, { stroke: "#22C55E", strokeWidth: 1.8 });
    case "shirt": return S(size, <path d="M8 3L3 6l2 4 2-1v12h10V9l2 1 2-4-5-3a4 4 0 0 1-8 0z" />, { fill: "#16251D", stroke: "#F4F7F2", strokeWidth: 1.6 });
    case "glove": return S(size, <path d="M7 21v-6L5 11V6m3 5V4m3 7V3m3 8V4m3 9l-2 3v5H7" />, { stroke: "#F4F7F2", strokeWidth: 1.7 });
    case "coin": return S(size, <><circle cx="12" cy="12" r="9" fill="#F5C451" fillOpacity=".2" /><path d="M12 7v10M9.5 9.5h4a1.5 1.5 0 0 1 0 3h-3a1.5 1.5 0 0 0 0 3h4.5" /></>, { stroke: "#F5C451", strokeWidth: 1.8 });
    case "yellow": return S(size, <rect x="6" y="3" width="12" height="18" rx="2" fill="#FACC15" transform="rotate(8 12 12)" />);
    case "red": return S(size, <rect x="6" y="3" width="12" height="18" rx="2" fill="#EF4444" transform="rotate(8 12 12)" />);
    case "home": return S(size, <path d="M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" />, { stroke: "currentColor", strokeWidth: 1.8 });
    case "matches": return S(size, <><circle cx="12" cy="12" r="9.5" /><path d="M12 7.5l3.8 2.8-1.4 4.4H9.6L8.2 10.3z" /></>, { stroke: "currentColor", strokeWidth: 1.7 });
    case "sessions": return S(size, <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4M16 3v4" /></>, { stroke: "currentColor", strokeWidth: 1.8 });
    case "players": return S(size, <><circle cx="9" cy="8" r="3.2" /><path d="M3 20c0-3.5 2.7-6 6-6s6 2.5 6 6" /><circle cx="17" cy="9" r="2.5" /><path d="M16 14.2c3 .2 5 2.3 5 5.3" /></>, { stroke: "currentColor", strokeWidth: 1.8 });
    case "leaders": return S(size, <><path d="M8 4h8v6a4 4 0 0 1-8 0V4z" /><path d="M8 6H4v1a4 4 0 0 0 4 4M16 6h4v1a4 4 0 0 1-4 4M12 14v4M8 21h8" /></>, { stroke: "currentColor", strokeWidth: 1.8 });
    case "more": return S(size, <path d="M4 6h16M4 12h16M4 18h16" />, { stroke: "currentColor", strokeWidth: 2 });
    default: return <></>;
  }
}

export const CardIcon = ({ kind }: { kind: "yellow" | "red" }) => <span className={`kcard ${kind === "yellow" ? "y" : "r"}`} />;

export const PITCH = (
  <svg className="pitch" viewBox="0 0 400 220" preserveAspectRatio="xMidYMid slice" fill="none" stroke="#C5F43D" strokeOpacity=".28" strokeWidth="1.5">
    <rect x="10" y="10" width="380" height="200" rx="4" /><path d="M200 10v200" /><circle cx="200" cy="110" r="32" /><circle cx="200" cy="110" r="2" fill="#C5F43D" />
    <rect x="10" y="60" width="52" height="100" /><rect x="10" y="85" width="20" height="50" /><rect x="338" y="60" width="52" height="100" /><rect x="370" y="85" width="20" height="50" />
  </svg>
);
