import { useEffect, useMemo, useRef } from "react";
import { Link, useOutletContext } from "react-router-dom";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { plural } from "../data";

const escape = (s) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

export default function MapView() {
  const data = useOutletContext();
  const ref = useRef(null);
  const located = useMemo(() => data.places.filter((p) => p.location), [data]);
  const approx = located.filter((p) => p.location.approx).length;

  useEffect(() => {
    if (!ref.current || located.length === 0) return;
    const map = L.map(ref.current, { scrollWheelZoom: false });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    const markers = located.map((p) =>
      L.marker([p.location.lat, p.location.lon], {
        icon: L.divIcon({
          className: "",
          html: `<span class="pin${p.location.approx ? " pin-approx" : ""}">${p.rank}</span>`,
          iconSize: [30, 30],
          iconAnchor: [15, 15],
        }),
        title: p.name,
      })
        .bindPopup(
          `<strong style="font-family:var(--serif);font-size:17px">${escape(p.name)}</strong><br>` +
            (p.location.approx ? `<em>Somewhere in ${escape(p.location.approx)}</em><br>` : "") +
            `${p.positive} of ${plural(p.people, "person", "people")} positive<br>` +
            `<a href="/city/${data.slug}?open=${encodeURIComponent(p.id)}">Read reviews</a>`
        )
        .addTo(map)
    );
    map.fitBounds(L.featureGroup(markers).getBounds().pad(0.15));
    return () => map.remove();
  }, [data, located]);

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
      <p className="text-sm muted mt-3">
        {located.length} of {plural(data.places.length, "ranked place")} on the map
        {approx > 0 && <> ({approx} shown at their neighbourhood, with a dashed pin, because OpenStreetMap doesn't list them)</>}.
        Every place has a Google Maps link in Top places.
      </p>
    </section>
  );
}
