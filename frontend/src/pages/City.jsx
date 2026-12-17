import { useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Search } from "lucide-react";
import PlaceRow from "../components/PlaceRow";
import Quote from "../components/Quote";
import { formatCount, formatDate, useJson } from "../data";

function matches(place, q) {
  if (!q) return true;
  const hay = [place.name, place.area, place.category, ...place.aliases, ...place.dishes.map((d) => d.name)]
    .join(" ")
    .toLowerCase();
  return q.split(/\s+/).every((word) => hay.includes(word));
}

function Side({ title, children }) {
  return (
    <section className="rule-top pt-3 pb-8">
      <h2 className="label mb-4">{title}</h2>
      {children}
    </section>
  );
}

export default function City() {
  const { slug } = useParams();
  const { data, error, loading } = useJson(`/data/${slug}.json`);
  const [params, setParams] = useSearchParams();
  const [openId, setOpenId] = useState(null);

  const category = params.get("category") || "";
  const q = (params.get("q") || "").trim().toLowerCase();

  const setParam = (key, value) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };

  const places = useMemo(
    () => (data?.places ?? []).filter((p) => (!category || p.category === category) && matches(p, q)),
    [data, category, q]
  );
  const byId = useMemo(() => Object.fromEntries((data?.places ?? []).map((p) => [p.id, p])), [data]);

  const jumpTo = (id) => {
    setParams({}, { replace: true });
    setOpenId(id);
    requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" }));
  };

  if (loading) return <p className="muted py-24">Loading…</p>;
  if (error || !data) {
    return (
      <div className="py-24">
        <p>{error?.message === "not-found" ? `There are no rankings for “${slug}” yet.` : "This city could not be loaded."}</p>
        <Link className="link" to="/">See all cities</Link>
      </div>
    );
  }

  const subs = data.subreddits.map((s) => `r/${s}`).join(" and ");
  const trending = data.trending.map((id) => byId[id]).filter(Boolean);

  return (
    <main>
      <section className="py-12 md:py-16">
        <h1 className="display">{data.name}</h1>
        <p className="mt-6 max-w-2xl text-lg">
          The {data.places.length} places people in {subs} recommend most, from{" "}
          <span className="num">{formatCount(data.stats.threads)}</span> threads and{" "}
          <span className="num">{formatCount(data.stats.comments)}</span> comments.
        </p>
        <p className="mt-2 text-sm muted">Updated {formatDate(data.generated_at)}</p>
      </section>

      <div className="grid gap-12 lg:grid-cols-12">
        <section className="lg:col-span-8">
          <div className="rule-top pt-4 pb-2 grid gap-4">
            <label className="flex items-center gap-3">
              <Search size={18} aria-hidden />
              <input
                className="search"
                placeholder="Search places, dishes or areas"
                aria-label="Search places, dishes or areas"
                value={params.get("q") || ""}
                onChange={(e) => setParam("q", e.target.value)}
              />
            </label>
            {data.categories.length > 1 && (
              <div className="flex flex-wrap gap-2" role="group" aria-label="Category">
                <button className="chip" aria-pressed={!category} onClick={() => setParam("category", "")}>
                  All
                </button>
                {data.categories.map((c) => (
                  <button key={c} className="chip" aria-pressed={category === c} onClick={() => setParam("category", category === c ? "" : c)}>
                    {c}
                  </button>
                ))}
              </div>
            )}
            <p className="text-xs muted flex items-center gap-4">
              <span className="inline-flex items-center gap-1.5"><i className="inline-block w-3 h-1" style={{ background: "var(--accent)" }} /> positive</span>
              <span className="inline-flex items-center gap-1.5"><i className="inline-block w-3 h-1" style={{ background: "#b5b5b5" }} /> mixed</span>
              <span className="inline-flex items-center gap-1.5"><i className="inline-block w-3 h-1" style={{ background: "var(--ink)" }} /> negative</span>
              <span>comments about each place</span>
            </p>
          </div>

          {places.length === 0 ? (
            <p className="hair py-8">
              No places match.{" "}
              <button className="link" style={{ all: "unset", cursor: "pointer", textDecoration: "underline" }} onClick={() => setParams({}, { replace: true })}>
                Clear filters
              </button>
            </p>
          ) : (
            <ol>
              {places.map((p) => (
                <PlaceRow key={p.id} place={p} open={openId === p.id} onToggle={() => setOpenId(openId === p.id ? null : p.id)} />
              ))}
            </ol>
          )}
        </section>

        <aside className="lg:col-span-4">
          {trending.length > 0 && (
            <Side title="Talked about this month">
              <ul className="grid gap-2">
                {trending.map((p) => (
                  <li key={p.id} className="flex justify-between gap-4">
                    <button className="link text-left" style={{ all: "unset", cursor: "pointer" }} onClick={() => jumpTo(p.id)}>
                      <span className="link">{p.name}</span>
                    </button>
                    <span className="num text-sm muted">{p.recent_mentions} new mentions</span>
                  </li>
                ))}
              </ul>
            </Side>
          )}

          {data.top_dishes.length > 0 && (
            <Side title="Most mentioned dishes">
              <div className="flex flex-wrap gap-2">
                {data.top_dishes.map((d) => (
                  <button key={d.name} className="chip" aria-pressed={q === d.name} onClick={() => setParam("q", q === d.name ? "" : d.name)}>
                    {d.name} <span className="num muted">{d.count}</span>
                  </button>
                ))}
              </div>
            </Side>
          )}

          {data.avoid.length > 0 && (
            <Side title="People warn about">
              <ul className="grid gap-6">
                {data.avoid.map((p) => (
                  <li key={p.id}>
                    <p className="font-bold">{p.name}</p>
                    <p className="text-xs muted mb-2 num">
                      {p.negative} of {p.mentions} mentions negative
                    </p>
                    {p.quotes.filter((x) => x.sentiment === "negative").slice(0, 1).map((x) => (
                      <Quote key={x.url} quote={x} />
                    ))}
                  </li>
                ))}
              </ul>
            </Side>
          )}
        </aside>
      </div>
    </main>
  );
}
