import { Link, useOutletContext, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import Plate from "../components/Plate";
import { Trend } from "../components/PlaceCard";
import { plural, titleCase } from "../data";

export default function DishRanking() {
  const data = useOutletContext();
  const { dish, slug } = useParams();
  const entry = data.dishes.find((d) => d.slug === dish);
  const byId = Object.fromEntries(data.places.map((p) => [p.id, p]));

  if (!entry) {
    return (
      <p className="card p-6">
        No ranking for this dish yet. <Link className="link" to={`/city/${slug}/dishes`}>See all dishes</Link>
      </p>
    );
  }

  return (
    <section className="max-w-3xl">
      <Link to={`/city/${slug}/dishes`} className="link inline-flex items-center gap-1 text-sm mb-4">
        <ArrowLeft size={14} aria-hidden /> All dishes
      </Link>
      <h2 className="serif text-4xl md:text-5xl font-semibold m-0">
        Best {entry.name} in {data.name}
      </h2>
      <p className="muted mt-2 mb-8">
        Ranked only from what {plural(entry.people, "person", "people")} said about the {entry.name} itself.
      </p>
      <ol className="grid gap-4 p-0 m-0 list-none">
        {entry.places.map((r, i) => {
          const p = byId[r.id];
          if (!p) return null;
          return (
            <li key={r.id} className="card p-5 grid grid-cols-[64px_1fr] gap-4 items-center rise" style={{ animationDelay: `${Math.min(i, 8) * 40}ms` }}>
              <Plate rank={i + 1} positive={r.positive} negative={r.negative} mixed={r.people - r.positive - r.negative} size={64} />
              <div>
                <p className="flex flex-wrap items-center gap-x-3 gap-y-1 m-0">
                  <span className="serif text-2xl font-semibold leading-tight">{p.name}</span>
                  <Trend trend={p.trend} />
                </p>
                <p className="text-sm muted mt-1 mb-0">
                  {[p.area && titleCase(p.area), p.price].filter(Boolean).join(" · ")}
                  {(p.area || p.price) && " · "}
                  {r.positive} of {plural(r.people, "person", "people")} recommend the {entry.name} ·{" "}
                  <Link className="link" to={`/city/${slug}?open=${p.id}`}>reviews</Link>
                </p>
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
