import { lazy, Suspense } from "react";
import { Link, Route, Routes } from "react-router-dom";
import Home from "./pages/Home";
import CityLayout from "./pages/CityLayout";
import TopPlaces from "./pages/TopPlaces";
import Dishes from "./pages/Dishes";
import DishRanking from "./pages/DishRanking";

const MapView = lazy(() => import("./pages/MapView"));

function NotFound() {
  return (
    <div className="py-24">
      <p className="serif text-3xl">Page not found.</p>
      <Link className="link" to="/">See all cities</Link>
    </div>
  );
}

export default function App() {
  return (
    <div className="wrap">
      <header className="flex items-center justify-between py-4 md:py-6">
        <Link to="/" className="serif text-2xl font-semibold" style={{ textDecoration: "none" }}>
          CityEatsInsight
        </Link>
      </header>
      {/* reserve a screen of height so the footer doesn't jump when a page's data arrives */}
      <div style={{ minHeight: "100svh" }}>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/city/:slug" element={<CityLayout />}>
          <Route index element={<TopPlaces />} />
          <Route path="dishes" element={<Dishes />} />
          <Route path="dishes/:dish" element={<DishRanking />} />
          <Route
            path="map"
            element={
              <Suspense fallback={<p className="muted py-12">Loading map…</p>}>
                <MapView />
              </Suspense>
            }
          />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
      </div>
      <footer className="mt-24 py-10 text-sm muted grid gap-3 md:grid-cols-2" style={{ borderTop: "1px solid var(--oat)" }}>
        <p>
          Rankings come from public Reddit threads. An AI model reads each comment and notes which places it recommends
          or warns about. Each person counts once per place, and every quote links back to its comment.
        </p>
        <p>
          Not affiliated with Reddit or with any place listed. Opinions are the commenters' own. Map data ©
          OpenStreetMap contributors.
        </p>
      </footer>
    </div>
  );
}
