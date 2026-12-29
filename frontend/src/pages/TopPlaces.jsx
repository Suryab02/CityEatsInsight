import { useEffect, useMemo, useState } from "react";
import { useOutletContext, useSearchParams } from "react-router-dom";
import { LocateFixed, Search } from "lucide-react";
import PlaceCard from "../components/PlaceCard";
import Quote from "../components/Quote";
import { distanceKm, formatKm, plural, titleCase } from "../data";

const PRICES = ["₹", "₹₹", "₹₹₹"];
// "" is all time; the rest are rankings built only from comments in that window
const PERIODS = [
  ["", "All time"],
  ["year", "1 year"],
  ["3months", "3 months"],
  ["month", "1 month"],
];
const PERIOD_PHRASE = { year: "the past year", "3months": "the past 3 months", month: "the past month" };
const PRICE_LABEL = { "₹": "Budget", "₹₹": "Mid-range", "₹₹₹": "Pricey" };

function matches(place, q) {
  if (!q) return true;
  const hay = [place.name, place.area, place.category, ...place.aliases, ...place.dishes.map((d) => d.name),
    ...place.branches.map((b) => b.name)].join(" ").toLowerCase();
  return q.split(/\s+/).every((w) => hay.includes(w));
}

function Side({ title, children }) {
  return (
    <section className="card p-6">
      <h2 className="serif text-xl font-semibold m-0 mb-4">{title}</h2>
      {children}
    </section>
  );
}

export default function TopPlaces() {
  const data = useOutletContext();
  const [params, setParams] = useSearchParams();
  const [openId, setOpenId] = useState(params.get("open"));

  const periodKey = data.periods?.[params.get("period")] ? params.get("period") : "";
  const period = periodKey ? data.periods[periodKey] : null;
  const pool = period ? period.places : data.places;
  const category = params.get("category") || "";
  const price = params.get("price") || "";
  const q = (params.get("q") || "").trim().toLowerCase();

  const setParam = (key, value) => {
    const next = new URLSearchParams(params);
    next.delete("open");
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };

  const area = params.get("area") || "";
  const [here, setHere] = useState(null); // {lat, lon} once the person shares their location
  const [locating, setLocating] = useState(""); // "", "asking" or an error message

  const places = useMemo(() => {
    const list = pool.filter(
      (p) => (!category || p.category === category) && (!price || p.price === price) && (!area || titleCase(p.area || "") === area) && matches(p, q)
    );
    if (!here) return list;
    const withKm = list.map((p) => ({ p, km: p.location ? distanceKm(here, p.location) : null }));
    // nearest first; places without a map pin keep their rank order at the end
    return withKm.sort((a, b) => (a.km ?? Infinity) - (b.km ?? Infinity)).map(({ p, km }) => ({ ...p, km }));
  }, [pool, category, price, area, q, here]);

  // neighbourhoods with at least two ranked places, most places first
  const areas = useMemo(() => {
    const count = {};
    for (const p of data.places) if (p.area) count[titleCase(p.area)] = (count[titleCase(p.area)] || 0) + 1;
    return Object.keys(count).filter((a) => count[a] > 1).sort((a, b) => count[b] - count[a] || a.localeCompare(b)).slice(0, 40);
  }, [data]);

  const nearMe = () => {
    if (here) return setHere(null);
    if (!navigator.geolocation) return setLocating("This browser can't share your location.");
    setLocating("asking");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setHere({ lat: pos.coords.latitude, lon: pos.coords.longitude });
        setLocating("");
      },
      (err) => setLocating(err.code === 1 ? "Location is blocked. Allow it for this site in your browser settings to sort by distance." : "Couldn't find your location. Try again."),
      { enableHighAccuracy: false, timeout: 15000, maximumAge: 300000 }
    );
  };
  const nearest = here ? places.find((p) => p.km != null) : null;
  const unpinned = here ? places.filter((p) => p.km == null).length : 0;
  const byId = useMemo(() => Object.fromEntries(data.places.map((p) => [p.id, p])), [data]);
  const pricesPresent = PRICES.filter((p) => data.places.some((x) => x.price === p));

  const clearFilters = () => setParams(periodKey ? { period: periodKey } : {}, { replace: true });
  const jumpTo = (id) => {
    setParams({}, { replace: true });
    setOpenId(id);
  };
  useEffect(() => {
    if (openId) requestAnimationFrame(() => document.getElementById(openId)?.scrollIntoView({ behavior: "smooth", block: "start" }));
  }, [openId]);

  const trending = data.trending.map((id) => byId[id]).filter(Boolean);
  const worse = data.worse.map((id) => byId[id]).filter(Boolean);

  return (
    <div className="grid gap-10 lg:grid-cols-12">
      <section className="lg:col-span-8 min-w-0">
        <div className="grid gap-3 sm:gap-4 mb-5 sm:mb-6">
          {data.periods && (
            <div className="grid gap-2">
              <div className="seg" role="group" aria-label="Time period">
                {PERIODS.map(([key, label]) => (
                  <button key={key || "all"} aria-pressed={periodKey === key} onClick={() => setParam("period", key)}>
                    {label}
                  </button>
                ))}
              </div>
              <p className="text-xs sm:text-sm muted m-0">
                {period ? (
                  <>
                    Top {plural(period.places.length, "place")} from what{" "}
                    <span className="num">{plural(period.people, "person", "people")}</span> said in {PERIOD_PHRASE[periodKey]}.
                    {period.places.length < 10 && " Fewer people have posted in this window, so the list is short."}
                  </>
                ) : (
                  <>Every comment counts, with recent ones weighing more.</>
                )}
              </p>
            </div>
          )}
          <label className="relative block">
            <Search size={18} className="absolute left-4 top-1/2 -translate-y-1/2 muted" aria-hidden />
            <input
              className="field"
              placeholder="Search places, dishes or areas"
              aria-label="Search places, dishes or areas"
              value={params.get("q") || ""}
              onChange={(e) => setParam("q", e.target.value)}
            />
          </label>
          <div className="flex flex-wrap gap-2.5 items-center">
            <button className="out-btn" aria-pressed={!!here} onClick={nearMe} disabled={locating === "asking"}>
              <LocateFixed size={16} aria-hidden /> {locating === "asking" ? "Finding you…" : here ? "Nearest first" : "Near me"}
            </button>
            {areas.length > 0 && (
              <select className="out-btn select" aria-label="Area" value={area} onChange={(e) => setParam("area", e.target.value)}>
                <option value="">All areas</option>
                {areas.map((a) => (
                  <option key={a} value={a}>{a}</option>
                ))}
              </select>
            )}
          </div>
          {locating && locating !== "asking" && <p className="text-sm m-0" role="status">{locating}</p>}
          {nearest && (
            <p className="text-sm muted m-0" role="status">
              {nearest.km > 40
                ? `You're about ${formatKm(nearest.km)} from the closest place here, so this is just the nearest first.`
                : "Sorted by distance from you, as the crow flies."}
              {unpinned > 0 && ` ${plural(unpinned, "place")} without a map pin ${unpinned === 1 ? "is" : "are"} listed after.`}
            </p>
          )}
          <div className="chip-row flex gap-2 md:flex-wrap" role="group" aria-label="Filters">
            <button className="chip" aria-pressed={!category && !price && !area} onClick={clearFilters}>
              All
            </button>
            {data.categories.map((c) => (
              <button key={c} className="chip" aria-pressed={category === c} onClick={() => setParam("category", category === c ? "" : c)}>
                {c}
              </button>
            ))}
            {pricesPresent.map((p) => (
              <button key={p} className="chip" aria-pressed={price === p} onClick={() => setParam("price", price === p ? "" : p)} title={PRICE_LABEL[p]}>
                {p} <span className="sr-only">{PRICE_LABEL[p]}</span>
              </button>
            ))}
          </div>
          <p className="text-xs muted hidden sm:flex flex-wrap items-center gap-x-4 gap-y-1">
            <span>Plate rim shows how people felt:</span>
            <span className="inline-flex items-center gap-1.5"><i className="inline-block w-2.5 h-2.5 rounded-full" style={{ background: "var(--moss)" }} /> recommend</span>
            <span className="inline-flex items-center gap-1.5"><i className="inline-block w-2.5 h-2.5 rounded-full" style={{ background: "var(--ochre)" }} /> mixed</span>
            <span className="inline-flex items-center gap-1.5"><i className="inline-block w-2.5 h-2.5 rounded-full" style={{ background: "var(--ember)" }} /> warn against</span>
          </p>
        </div>

        {places.length === 0 ? (
          <p className="card p-6">
            {period && period.places.length === 0 ? (
              <>Not enough people have posted in {PERIOD_PHRASE[periodKey]} to rank places yet. </>
            ) : (
              <>No places match. </>
            )}
            <button className="plain-btn link" onClick={() => setParams({}, { replace: true })}>
              {period && period.places.length === 0 ? "Show all time" : "Clear filters"}
            </button>
          </p>
        ) : (
          <ol className="grid gap-3 sm:gap-4 p-0 m-0 list-none">
            {places.map((p, i) => (
              <PlaceCard key={p.id} place={p} distance={p.km} delay={Math.min(i, 8) * 40} open={openId === p.id} onToggle={() => setOpenId(openId === p.id ? null : p.id)} />
            ))}
          </ol>
        )}
      </section>

      <aside className="lg:col-span-4 grid gap-5 content-start min-w-0">
        {trending.length > 0 && (
          <Side title="Talked about this month">
            <ul className="grid gap-2.5">
              {trending.map((p) => (
                <li key={p.id} className="flex justify-between gap-4">
                  <button className="plain-btn link text-left" onClick={() => jumpTo(p.id)}>{p.name}</button>
                  <span className="text-sm muted num whitespace-nowrap">{plural(p.recent_people, "person", "people")}</span>
                </li>
              ))}
            </ul>
          </Side>
        )}

        {worse.length > 0 && (
          <Side title="Recent reviews worse">
            <p className="text-sm muted mb-3">Still ranked, but people in the last six months are much less happy than before.</p>
            <ul className="grid gap-2">
              {worse.map((p) => (
                <li key={p.id}><button className="plain-btn link" onClick={() => jumpTo(p.id)}>{p.name}</button></li>
              ))}
            </ul>
          </Side>
        )}

        {data.avoid.length > 0 && (
          <Side title="People warn about">
            <ul className="grid gap-6">
              {data.avoid.map((p) => (
                <li key={p.id}>
                  <p className="font-semibold m-0">{p.name}</p>
                  <p className="text-xs muted mb-2 num">{p.negative} of {plural(p.people, "person", "people")} negative</p>
                  {p.quotes.filter((x) => x.sentiment === "negative").slice(0, 1).map((x) => <Quote key={x.url} quote={x} />)}
                </li>
              ))}
            </ul>
          </Side>
        )}

        {data.closed.length > 0 && (
          <Side title="Reported closed">
            <p className="text-sm muted mb-3">Commenters say these have shut down, so they are left out of the rankings.</p>
            <ul className="grid gap-1">
              {data.closed.map((p) => <li key={p.id}>{p.name}{p.area && <span className="muted"> · {p.area}</span>}</li>)}
            </ul>
          </Side>
        )}
      </aside>
    </div>
  );
}
