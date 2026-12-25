import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Search, X } from "lucide-react";
import { formatDate, plural, useJson } from "../data";

const fold = (s) => (s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();

// A city matches on its name, URL slug, state or any other name people use for it (Bombay, Madras...).
function matches(city, q) {
  if (!q) return true;
  return [city.name, city.slug, city.state, ...(city.aliases || [])].some((s) => fold(s).includes(q));
}

function groupByState(list) {
  const groups = new Map();
  for (const c of list) {
    const key = c.state || "";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(c);
  }
  return [...groups.entries()].sort(([a], [b]) => (a === "") - (b === "") || a.localeCompare(b));
}

export default function Home() {
  const { data, error, loading } = useJson("/data/index.json");
  const [params, setParams] = useSearchParams();
  const query = params.get("q") || "";
  const state = params.get("state") || "";

  const set = (key, value) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };

  const built = useMemo(() => data?.cities ?? [], [data]);
  const all = useMemo(
    () => [...built, ...(data?.upcoming ?? []).map((c) => ({ ...c, upcoming: true }))],
    [built, data]
  );
  const states = useMemo(() => {
    const counts = new Map();
    for (const c of all) if (c.state) counts.set(c.state, (counts.get(c.state) || 0) + 1);
    return [...counts.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [all]);

  const q = fold(query);
  const keep = (c) => (!state || c.state === state) && matches(c, q);
  const ranked = built.filter(keep).sort((a, b) => b.people - a.people);
  const soon = all.filter((c) => c.upcoming && keep(c));
  // ranked cities get state headings once there are enough of them to need it
  const grouped = !q && !state && ranked.length >= 7 && states.length > 1;
  const groups = grouped ? groupByState(ranked) : [["", ranked]];
  const nothing = all.length > 0 && ranked.length === 0 && soon.length === 0;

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
        <div className="flex flex-wrap items-end justify-between gap-4 mb-5">
          <div>
            <h2 className="serif text-3xl font-semibold m-0">Pick a city</h2>
            {built.length > 0 && (
              <p className="text-sm muted mt-1 mb-0">
                {plural(built.length, "city", "cities")} ranked
                {data?.upcoming?.length > 0 && <>, {data.upcoming.length} more on the way</>}
              </p>
            )}
          </div>
          {all.length > 1 && (
            <label className="relative w-full md:max-w-sm">
              <Search size={18} className="absolute left-4 top-1/2 -translate-y-1/2 muted" aria-hidden />
              <input
                className="field"
                type="search"
                placeholder="Search a city or state"
                aria-label="Search a city or state"
                value={query}
                onChange={(e) => set("q", e.target.value)}
              />
            </label>
          )}
        </div>

        {states.length > 1 && (
          <div className="chip-row flex gap-2 md:flex-wrap mb-8" role="group" aria-label="Filter by state">
            <button className="chip" aria-pressed={!state} onClick={() => set("state", "")}>
              All states
            </button>
            {states.map(([s, n]) => (
              <button key={s} className="chip" aria-pressed={state === s} onClick={() => set("state", state === s ? "" : s)}>
                {s} <span className="num opacity-60">{n}</span>
              </button>
            ))}
          </div>
        )}

        {loading && <p className="muted">Loading…</p>}
        {(error || (data && all.length === 0)) && (
          <p className="card p-6">The first city rankings are being prepared from Reddit right now. Check back soon.</p>
        )}
        {nothing && (
          <div className="card p-6 flex flex-wrap items-center justify-between gap-4">
            <p className="m-0">
              No city matches “{query}”{state && <> in {state}</>}.
            </p>
            <button className="chip" onClick={() => setParams({}, { replace: true })}>
              <X size={14} className="inline -mt-0.5" aria-hidden /> Clear search
            </button>
          </div>
        )}

        <div className="grid gap-12">
          {grouped ? (
            // state groups flow side by side, so states with one city don't each take a full row
            <div className="grid gap-x-5 gap-y-10 md:grid-cols-2 lg:grid-cols-3 items-start">
              {groups.map(([groupState, list]) => (
                <section key={groupState || "other"} aria-label={groupState || "Other cities"}>
                  <h3 className="serif text-xl font-semibold mb-3 flex items-baseline gap-3">
                    {groupState || "Other"}
                    <span className="text-sm muted font-normal num">{plural(list.length, "city", "cities")}</span>
                  </h3>
                  <ul className="grid gap-5">
                    {list.map((c) => (
                      <li key={c.slug} className="rise">
                        <CityCard city={c} showState={false} />
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>
          ) : (
            ranked.length > 0 && (
              <ul className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
                {ranked.map((c, i) => (
                  <li key={c.slug} className="rise" style={{ animationDelay: `${Math.min(i, 8) * 50}ms` }}>
                    <CityCard city={c} showState />
                  </li>
                ))}
              </ul>
            )
          )}

          {soon.length > 0 && (
            <section aria-label="Coming soon">
              <h3 className="serif text-xl font-semibold mb-1">Coming soon</h3>
              <p className="text-sm muted mt-0 mb-4">Rankings for these cities are being built from Reddit.</p>
              <ul className="upcoming-list">
                {soon.map((c) => (
                  <li key={c.slug}>
                    <span className="font-medium">{c.name}</span>
                    {c.state && c.state !== c.name && <span className="muted text-sm"> · {c.state}</span>}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </section>
    </main>
  );
}

function CityCard({ city: c, showState }) {
  return (
    <Link to={`/city/${c.slug}`} className="card card-link block p-6 h-full" style={{ textDecoration: "none" }}>
      <div className="flex items-baseline justify-between gap-4">
        <span className="serif text-[34px] font-semibold leading-none">{c.name}</span>
        <span className="text-sm muted num whitespace-nowrap">{plural(c.places, "place")}</span>
      </div>
      {showState && c.state && <p className="text-sm muted mt-1 mb-0">{c.state}</p>}
      {c.top?.length > 0 && (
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
  );
}
