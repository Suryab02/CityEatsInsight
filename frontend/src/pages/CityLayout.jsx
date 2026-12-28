import { Link, NavLink, Outlet, useParams } from "react-router-dom";
import { formatCount, formatDate, useJson } from "../data";

export default function CityLayout() {
  const { slug } = useParams();
  const { data, error, loading } = useJson(`/data/${slug}.json`);

  if (loading) return <p className="muted py-24">Loading…</p>;
  if (error || !data) {
    return (
      <div className="py-24">
        <p className="serif text-3xl">
          {error?.message === "not-found" ? `There are no rankings for “${slug}” yet.` : "This city could not be loaded."}
        </p>
        <Link className="link" to="/">See all cities</Link>
      </div>
    );
  }

  const subs = data.subreddits.map((s) => `r/${s}`).join(" and ");
  const tabs = [
    { to: `/city/${slug}`, label: "Top places", end: true },
    { to: `/city/${slug}/dishes`, label: "By dish" },
    { to: `/city/${slug}/map`, label: "Map" },
  ];

  return (
    <main>
      <section className="pt-2 pb-6 md:pt-12 md:pb-10">
        <h1 className={`display ${data.name.length > 12 ? "display-long" : ""}`}>{data.name}</h1>
        <p className="mt-3 md:mt-6 mb-0 max-w-2xl md:text-lg">
          What <span className="num">{formatCount(data.stats.people)}</span> people in {subs} recommend, from{" "}
          <span className="num">{formatCount(data.stats.threads)}</span> threads and{" "}
          <span className="num">{formatCount(data.stats.comments)}</span> comments.
        </p>
        <p className="mt-1 text-sm muted">Updated {formatDate(data.generated_at)}</p>
      </section>

      <nav className="flex flex-wrap gap-1 mb-5 md:mb-8" aria-label="City views">
        {tabs.map((t) => (
          <NavLink key={t.to} to={t.to} end={t.end} className={({ isActive }) => `tab ${isActive ? "active" : ""}`}>
            {t.label}
          </NavLink>
        ))}
      </nav>

      <Outlet context={data} />
    </main>
  );
}
