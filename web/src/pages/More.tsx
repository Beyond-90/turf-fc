import { Link } from "react-router-dom";
import { Section } from "../components/ui";

export default function More() {
  return <div className="stack"><Section title="More" />
    <Link className="btn" to="/auction">Auction & Squads</Link>
    <Link className="btn" to="/admin">Admin & Settings</Link></div>;
}
