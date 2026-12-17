import { ChevronDown, MapPin } from "lucide-react";
import ApprovalBar from "./ApprovalBar";
import Quote from "./Quote";

export default function PlaceRow({ place, open, onToggle }) {
  const panelId = `place-${place.id}`;

  return (
    <li className="hair" id={place.id}>
      <button className="row-btn" aria-expanded={open} aria-controls={panelId} onClick={onToggle}>
        <span className={`rank ${place.rank <= 3 ? "top" : ""}`}>{String(place.rank).padStart(2, "0")}</span>
        <span className="min-w-0">
          <span className="block text-xl md:text-2xl font-bold tracking-tight">{place.name}</span>
          <span className="block text-sm muted mt-0.5">
            {[place.category !== "Other" && place.category, place.area].filter(Boolean).join(" · ")}
          </span>
          {place.dishes.length > 0 && (
            <span className="block text-sm mt-2">
              Known for {place.dishes.slice(0, 3).map((d) => d.name).join(", ")}
            </span>
          )}
          <span className="block mt-3 max-w-md">
            <ApprovalBar positive={place.positive} mixed={place.mixed} negative={place.negative} />
          </span>
          <span className="block text-xs muted mt-1.5 num">
            {place.positive} of {place.mentions} mentions positive · {place.threads} thread{place.threads === 1 ? "" : "s"}
          </span>
        </span>
        <ChevronDown
          size={20}
          aria-hidden
          style={{ transform: open ? "rotate(180deg)" : "none", transition: "transform 150ms" }}
        />
      </button>

      {open && (
        <div id={panelId} className="pb-8 md:pl-[104px] grid gap-5">
          {place.quotes.map((q) => (
            <Quote key={q.url} quote={q} />
          ))}
          <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm">
            <a className="link inline-flex items-center gap-1" href={place.maps_url} target="_blank" rel="noopener noreferrer">
              <MapPin size={14} aria-hidden /> Open in Google Maps
            </a>
            {place.aliases.length > 0 && <span className="muted">Also written as {place.aliases.join(", ")}</span>}
          </div>
        </div>
      )}
    </li>
  );
}
