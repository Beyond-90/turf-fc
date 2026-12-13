import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import { BottomNav } from "./components/BottomNav";
import { Skeleton } from "./components/ui";
import Home from "./pages/Home";
import Matches from "./pages/Matches";

// Heavier or admin-only screens load on demand so the first paint stays fast.
const Sessions = lazy(() => import("./pages/Sessions"));
const Players = lazy(() => import("./pages/Players"));
const Leaders = lazy(() => import("./pages/Leaders"));
const More = lazy(() => import("./pages/More"));
const Auction = lazy(() => import("./pages/Auction"));
const Admin = lazy(() => import("./pages/Admin"));

export default function App() {
  return (
    <div className="app">
      <Suspense fallback={<Skeleton />}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/matches" element={<Matches />} />
          <Route path="/matches/:id" element={<Matches />} />
          <Route path="/sessions" element={<Sessions />} />
          <Route path="/sessions/:id" element={<Sessions />} />
          <Route path="/players" element={<Players />} />
          <Route path="/players/:id" element={<Players />} />
          <Route path="/leaders" element={<Leaders />} />
          <Route path="/more" element={<More />} />
          <Route path="/auction" element={<Auction />} />
          <Route path="/admin" element={<Admin />} />
          <Route path="*" element={<Home />} />
        </Routes>
      </Suspense>
      <BottomNav />
    </div>
  );
}
