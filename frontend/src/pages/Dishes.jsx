import { Link, useOutletContext } from "react-router-dom";
import { plural, titleCase } from "../data";

export default function Dishes() {
  const data = useOutletContext();
  const byId = Object.fromEntries(data.places.map((p) => [p.id, p]));

  if (data.dishes.length === 0) return <p className="card p-6">Not enough dish mentions yet to rank places by dish.</p>;

  return (
    <ul className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3 p-0 m-0 list-none">
      {data.dishes.map((d, i) => (
        <li key={d.slug} className="rise" style={{ animationDelay: `${Math.min(i, 9) * 50}ms` }}>
          <Link to={d.slug} className="card card-link block p-6 h-full" style={{ textDecoration: "none" }}>
            <p className="serif text-[30px] font-semibold leading-none m-0">{titleCase(d.name)}</p>
            <p className="text-sm muted mt-2 mb-4">{plural(d.people, "person", "people")} talked about it</p>
            <ol className="grid gap-1.5 p-0 m-0 list-none">
              {d.places.slice(0, 3).map((r, j) => (
                <li key={r.id} className="flex gap-3">
                  <span className="serif num" style={{ color: "var(--terracotta)" }}>{j + 1}</span>
                  <span>{byId[r.id]?.name ?? r.id}</span>
                </li>
              ))}
            </ol>
          </Link>
        </li>
      ))}
    </ul>
  );
}
