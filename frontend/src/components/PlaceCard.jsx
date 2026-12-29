import { ChevronDown, MapPin, TrendingDown, TrendingUp, UtensilsCrossed } from "lucide-react";
import Plate from "./Plate";
import Quote from "./Quote";
import { formatKm, plural, safeUrl, titleCase } from "../data";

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

// Zomato has no public search link to rely on, so ask Google for the place's Zomato page,
// using the same "name area city" words as the Maps link.
function zomatoUrl(place) {
  let words = place.name;
  try {
    words = new URL(place.maps_url).searchParams.get("query") || words;
  } catch {
    // keep the name
  }
  return `https://www.google.com/search?q=${encodeURIComponent(`zomato ${words}`)}`;
}

export default function PlaceCard({ place, open, onToggle, delay = 0, distance }) {
  const panelId = `panel-${place.id}`;
  const away = distance != null && `${place.location?.approx ? "About " : ""}${formatKm(distance)} away`;
  const meta = [away, place.category !== "Other" && place.category, place.area && titleCase(place.area), place.price].filter(Boolean);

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

          <div className="flex flex-wrap gap-2.5">
            <a className="out-btn maps" href={safeUrl(place.maps_url)} target="_blank" rel="noopener noreferrer">
              <MapPin size={16} aria-hidden /> Google Maps
            </a>
            <a className="out-btn zomato" href={zomatoUrl(place)} target="_blank" rel="noopener noreferrer">
              <UtensilsCrossed size={16} aria-hidden /> Zomato
            </a>
          </div>
          {(place.location?.osm || place.aliases.length > 0) && (
            <p className="flex flex-wrap gap-x-5 gap-y-1 text-sm muted -mt-2">
              {place.location?.osm && (
                <a className="link" href={safeUrl(place.location.osm)} target="_blank" rel="noopener noreferrer">
                  OpenStreetMap
                </a>
              )}
              {place.aliases.length > 0 && <span>Also written as {place.aliases.join(", ")}</span>}
            </p>
          )}
        </div>
      )}
    </li>
  );
}
