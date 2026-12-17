import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { formatDate, useJson } from "../data";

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
      <section className="py-12 md:py-20 grid gap-8 md:grid-cols-12">
        <h1 className="display md:col-span-8">Where locals say to eat.</h1>
        <p className="md:col-span-4 self-end text-lg">
          Restaurants, messes and cafes ranked by what people in each city's subreddit actually
          recommend, with the comments to back it up.
        </p>
      </section>

      <section className="rule-top">
        <div className="flex flex-wrap items-end justify-between gap-4 py-4">
          <h2 className="label">Cities</h2>
          {data?.cities?.length > 6 && (
            <input
              className="search max-w-xs"
              placeholder="Find a city"
              aria-label="Find a city"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          )}
        </div>

        {loading && <p className="muted py-6">Loading…</p>}
        {(error || (data && data.cities.length === 0)) && (
          <p className="py-6">
            No cities have been built yet. Run <code>python -m pipeline.run hyderabad</code> to build one.
          </p>
        )}
        {data && cities.length === 0 && data.cities.length > 0 && <p className="muted py-6">No city matches “{query}”.</p>}

        <ul className="grid md:grid-cols-2 lg:grid-cols-3">
          {cities.map((c) => (
            <li key={c.slug} className="hair">
              <Link to={`/city/${c.slug}`} className="block py-6 pr-6 group" style={{ textDecoration: "none" }}>
                <div className="flex items-baseline justify-between gap-4">
                  <span className="text-3xl font-bold tracking-tight group-hover:text-[var(--accent)]">{c.name}</span>
                  <span className="num text-sm muted">{c.places} places</span>
                </div>
                {c.top.length > 0 && (
                  <ol className="mt-3 text-sm">
                    {c.top.map((name, i) => (
                      <li key={name} className="flex gap-3">
                        <span className="num muted w-4">{i + 1}</span>
                        <span>{name}</span>
                      </li>
                    ))}
                  </ol>
                )}
                <p className="mt-3 text-xs muted">
                  {c.threads} threads · updated {formatDate(c.generated_at)}
                </p>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
