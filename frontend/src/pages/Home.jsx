import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Search } from "lucide-react";
import { formatDate, plural, useJson } from "../data";

export default function Home() {
  const { data, error, loading } = useJson("/data/index.json");
  const [query, setQuery] = useState("");

  const cities = useMemo(() => {
    const list = data?.cities ?? [];
    const q = query.trim().toLowerCase();
    return q ? list.filter((c) => c.name.toLowerCase().includes(q) || c.slug.includes(q)) : list;
  }, [data, query]);

  return (
    <main>
      <section className="pt-10 pb-14 md:pt-16 md:pb-20 grid gap-8 md:grid-cols-12 items-end">
        <h1 className="display md:col-span-8">
          Where locals <em>say</em> to eat.
        </h1>
        <p className="md:col-span-4 text-lg">
          Biryani joints, messes, cafes and street stalls, ranked by what people in each city's subreddit actually
          recommend, with their comments to back it up.
        </p>
      </section>

      <section>
        <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
          <h2 className="serif text-3xl font-semibold m-0">Pick a city</h2>
          {data?.cities?.length > 6 && (
            <label className="relative w-full max-w-xs">
              <Search size={18} className="absolute left-4 top-1/2 -translate-y-1/2 muted" aria-hidden />
              <input className="field" placeholder="Find a city" aria-label="Find a city" value={query} onChange={(e) => setQuery(e.target.value)} />
            </label>
          )}
        </div>

        {loading && <p className="muted">Loading…</p>}
        {(error || (data && data.cities.length === 0)) && (
          <p className="card p-6">
            No cities have been built yet. Run <code>python -m pipeline.run hyderabad</code> to build one.
          </p>
        )}
        {data && data.cities.length > 0 && cities.length === 0 && <p className="muted">No city matches “{query}”.</p>}

        <ul className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {cities.map((c, i) => (
            <li key={c.slug} className="rise" style={{ animationDelay: `${i * 60}ms` }}>
              <Link to={`/city/${c.slug}`} className="card card-link block p-6 h-full" style={{ textDecoration: "none" }}>
                <div className="flex items-baseline justify-between gap-4">
                  <span className="serif text-[34px] font-semibold leading-none">{c.name}</span>
                  <span className="text-sm muted num">{plural(c.places, "place")}</span>
                </div>
                {c.top.length > 0 && (
                  <ol className="mt-5 grid gap-1.5">
                    {c.top.map((name, j) => (
                      <li key={name} className="flex gap-3">
                        <span className="serif num" style={{ color: "var(--terracotta)" }}>{j + 1}</span>
                        <span>{name}</span>
                      </li>
                    ))}
                  </ol>
                )}
                {c.dishes?.length > 0 && (
                  <div className="mt-5 flex flex-wrap gap-1.5">
                    {c.dishes.map((d) => (
                      <span key={d} className="badge soft">{d}</span>
                    ))}
                  </div>
                )}
                <p className="mt-5 text-xs muted">
                  {plural(c.people, "person", "people")} · updated {formatDate(c.generated_at)}
                </p>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
