import { Link, Route, Routes } from "react-router-dom";
import Home from "./pages/Home";
import City from "./pages/City";

function NotFound() {
  return (
    <div className="py-24">
      <p>Page not found.</p>
      <Link className="link" to="/">Back to all cities</Link>
    </div>
  );
}

export default function App() {
  return (
    <div className="wrap">
      <header className="masthead">
        <Link to="/">CityEatsInsight</Link>
        <span className="text-sm muted hidden sm:inline">Where locals on Reddit say to eat</span>
      </header>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/city/:slug" element={<City />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
      <footer className="hair mt-24 py-8 text-sm muted grid gap-2 md:grid-cols-2">
        <p>
          Rankings are built from public Reddit threads. An AI model reads each comment and records
          which places it recommends or warns about; every quote links back to its comment.
        </p>
        <p>Not affiliated with Reddit or with any place listed. Opinions are the commenters' own.</p>
      </footer>
    </div>
  );
}
