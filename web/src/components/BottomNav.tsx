import { NavLink, useLocation } from "react-router-dom";
import { Icon, NAV } from "./ui";

export function BottomNav() {
  const { pathname } = useLocation();
  const moreActive = pathname.startsWith("/more") || pathname.startsWith("/auction") || pathname.startsWith("/admin");
  return (
    <nav className="bottomnav" aria-label="Primary"><div className="in">
      {NAV.map(([k, label, to]) => (
        <NavLink key={k} to={to} end={to === "/"} className={({ isActive }) => (k === "more" ? moreActive : isActive) ? "active" : ""} aria-label={label}><Icon kind={k} />{label}</NavLink>))}
    </div></nav>);
}
