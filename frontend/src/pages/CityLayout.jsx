import { useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useParams } from "react-router-dom";
import { formatCount, formatDate, useJson } from "../data";

export default function CityLayout() {
  const { slug } = useParams();
  const { data, error, loading } = useJson(`/data/${slug}.json`);
  const tabsRef = useRef(null);
  const [stuck, setStuck] = useState(false);
  useEffect(() => {
    const onScroll = () => setStuck((tabsRef.current?.getBoundingClientRect().top ?? 1) <= 0);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  useEffect(() => {
    if (data) document.title = `Best food in ${data.name}, as locals say | CityEatsInsight`;
    return () => {
      document.title = "CityEatsInsight: where locals say to eat";
    };
  }, [data]);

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
      <section className="pt-0 pb-4 md:pt-12 md:pb-10">
        <h1 className={`display city-title ${data.name.length > 12 ? "display-long" : ""}`}>{data.name}</h1>
        <p className="mt-2 md:mt-6 mb-0 max-w-2xl text-[0.9375rem] md:text-lg">
          What <span className="num">{formatCount(data.stats.people)}</span> people in {subs} recommend, from{" "}
          <span className="num">{formatCount(data.stats.threads)}</span> threads and{" "}
          <span className="num">{formatCount(data.stats.comments)}</span> comments.
        </p>
        <p className="mt-1 text-sm muted">Updated {formatDate(data.generated_at)}</p>
      </section>

      <nav ref={tabsRef} className={`city-tabs mb-4 md:mb-8 ${stuck ? "stuck" : ""}`} aria-label="City views">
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
