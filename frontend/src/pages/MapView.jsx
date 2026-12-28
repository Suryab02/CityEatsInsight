import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { plural, titleCase } from "../data";

const escape = (s) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// Fit the map to where most places are: a few far-off places (a highway dhaba, a hill station)
// would otherwise zoom it out so far that every pin in town lands on top of each other.
function coreBounds(points) {
  if (points.length < 5) return points;
  const mid = (xs) => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)];
  const lat = mid(points.map((p) => p[0]));
  const lon = mid(points.map((p) => p[1]));
  const dist = points.map((p) => Math.hypot(p[0] - lat, p[1] - lon));
  const limit = Math.max(mid(dist) * 3, 0.01);
  const core = points.filter((_, i) => dist[i] <= limit);
  return core.length >= points.length * 0.6 ? core : points;
}

export default function MapView() {
  const data = useOutletContext();
  const ref = useRef(null);
  const mapRef = useRef(null);
  const markersRef = useRef({});
  const [active, setActive] = useState(null);
  const located = useMemo(() => data.places.filter((p) => p.location), [data]);
  const approx = located.filter((p) => p.location.approx).length;

  useEffect(() => {
    if (!ref.current || located.length === 0) return;
    const map = L.map(ref.current, { scrollWheelZoom: false });
    mapRef.current = map;
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    markersRef.current = {};
    for (const p of located) {
      const marker = L.marker([p.location.lat, p.location.lon], {
        icon: L.divIcon({
          className: "",
          html: `<span class="pin${p.location.approx ? " pin-approx" : ""}${p.rank <= 3 ? " pin-top" : ""}">${p.rank}</span>`,
          iconSize: [30, 30],
          iconAnchor: [15, 15],
        }),
        title: p.name,
        zIndexOffset: 1000 - p.rank, // better-ranked pins sit on top where they overlap
      })
        .bindPopup(
          `<strong class="popup-name">${escape(p.name)}</strong>` +
            (p.location.approx ? `<em>Somewhere in ${escape(p.location.approx)}</em><br>` : "") +
            `<span class="popup-meta">#${p.rank} · ${p.positive} of ${plural(p.people, "person", "people")} positive</span>` +
            `<a class="popup-link" href="/city/${data.slug}?open=${encodeURIComponent(p.id)}">Read reviews →</a>`
        )
        .on("popupopen", () => setActive(p.id))
        .on("popupclose", () => setActive((a) => (a === p.id ? null : a)))
        .addTo(map);
      markersRef.current[p.id] = marker;
    }
    const core = coreBounds(located.map((p) => [p.location.lat, p.location.lon]));
    map.fitBounds(L.latLngBounds(core).pad(0.12), { maxZoom: 15 });
    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, [data, located]);

  const show = (p) => {
    const map = mapRef.current;
    const marker = markersRef.current[p.id];
    if (!map || !marker) return;
    ref.current.scrollIntoView({ behavior: "smooth", block: "center" });
    map.flyTo(marker.getLatLng(), Math.max(map.getZoom(), 15), { duration: 0.6 });
    map.once("moveend", () => marker.openPopup());
  };

  if (located.length === 0) {
    return (
      <p className="card p-6">
        None of the ranked places could be found on OpenStreetMap yet. Use the Google Maps link on each place in{" "}
        <Link className="link" to={`/city/${data.slug}`}>Top places</Link>.
      </p>
    );
  }

  return (
    <section>
      <div ref={ref} className="map-shell" />
      <p className="text-sm muted mt-3 mb-6">
        {located.length} of {plural(data.places.length, "ranked place")} on the map.
        {approx > 0 && <> Dashed pins ({approx}) mark the neighbourhood, where OpenStreetMap doesn't list the exact spot.</>}
      </p>
      <h2 className="serif text-xl font-semibold mb-3">Places on the map</h2>
      <ol className="map-list">
        {located.map((p) => (
          <li key={p.id}>
            <button className="map-item" aria-pressed={active === p.id} onClick={() => show(p)}>
              <span className="serif num map-rank">{p.rank}</span>
              <span className="min-w-0">
                <span className="block font-medium truncate">{p.name}</span>
                <span className="block text-xs muted truncate">
                  {p.location.approx ? `Around ${titleCase(p.location.approx)}` : p.area ? titleCase(p.area) : p.category}
                </span>
              </span>
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}
