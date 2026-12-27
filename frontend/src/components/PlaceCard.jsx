import { ChevronDown, MapPin, TrendingDown, TrendingUp } from "lucide-react";
import Plate from "./Plate";
import Quote from "./Quote";
import { plural, safeUrl, titleCase } from "../data";

export function Trend({ trend }) {
  if (trend === "worse")
    return (
      <span className="badge worse">
        <TrendingDown size={13} aria-hidden /> Recent reviews worse
      </span>
    );
  if (trend === "better")
    return (
      <span className="badge better">
        <TrendingUp size={13} aria-hidden /> Recent reviews better
      </span>
    );
  return null;
}

export default function PlaceCard({ place, open, onToggle, delay = 0 }) {
  const panelId = `panel-${place.id}`;
  const meta = [place.category !== "Other" && place.category, place.area && titleCase(place.area), place.price].filter(Boolean);

  return (
    <li id={place.id} className="card rise" style={{ animationDelay: `${delay}ms`, scrollMarginTop: 24 }}>
      <button className="row-btn" aria-expanded={open} aria-controls={panelId} onClick={onToggle}>
        <Plate rank={place.rank} positive={place.positive} mixed={place.mixed} negative={place.negative} breathe={place.rank === 1} />
        <span className="min-w-0 block">
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="serif text-[1.375rem] sm:text-2xl md:text-[1.75rem] font-semibold leading-tight">{place.name}</span>
            <Trend trend={place.trend} />
          </span>
          {meta.length > 0 && <span className="block text-sm muted mt-1">{meta.join(" · ")}</span>}
          {place.dishes.length > 0 && (
            <span className="block mt-1.5 sm:mt-2.5">
              Known for {place.dishes.slice(0, 3).map((d) => d.name).join(", ")}
            </span>
          )}
          <span className="block text-sm muted mt-1 sm:mt-2 num">
            {place.positive} of {plural(place.people, "person", "people")} positive · {plural(place.threads, "thread")}
          </span>
        </span>
        <ChevronDown
          size={22}
          aria-hidden
          style={{ transform: open ? "rotate(180deg)" : "none", transition: "transform 300ms var(--ease)", marginTop: 6 }}
        />
      </button>

      {open && (
        <div id={panelId} className="px-4 sm:px-5 pb-6 md:pl-[114px] grid gap-5 rise">
          {place.quotes.map((q) => (
            <Quote key={q.url} quote={q} />
          ))}

          {place.branches.length > 0 && (
            <div>
              <p className="text-sm font-semibold mb-2">Branches people mention</p>
              <ul className="flex flex-wrap gap-2">
                {place.branches.map((b) => (
                  <li key={b.name} className="badge soft num">
                    {titleCase(b.name)}: {b.positive} positive, {b.negative} negative
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
            <a className="link inline-flex items-center gap-1" href={safeUrl(place.maps_url)} target="_blank" rel="noopener noreferrer">
              <MapPin size={14} aria-hidden /> Open in Google Maps
            </a>
            {place.location?.osm && (
              <a className="link" href={safeUrl(place.location.osm)} target="_blank" rel="noopener noreferrer">
                OpenStreetMap
              </a>
            )}
            {place.aliases.length > 0 && <span className="muted">Also written as {place.aliases.join(", ")}</span>}
          </div>
        </div>
      )}
    </li>
  );
}
