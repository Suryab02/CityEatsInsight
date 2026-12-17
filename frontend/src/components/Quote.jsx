import { ExternalLink } from "lucide-react";
import { timeAgo } from "../data";

const TONE = { positive: "var(--accent)", mixed: "#b5b5b5", negative: "var(--ink)" };

export default function Quote({ quote }) {
  return (
    <figure className="pl-4" style={{ borderLeft: `2px solid ${TONE[quote.sentiment]}` }}>
      <blockquote className="m-0">“{quote.text}”</blockquote>
      <figcaption className="mt-1 text-xs muted flex flex-wrap gap-x-3">
        <span className="num">{quote.upvotes} upvotes</span>
        <span>{timeAgo(quote.date)}</span>
        <a className="link inline-flex items-center gap-1" href={quote.url} target="_blank" rel="noopener noreferrer">
          View comment <ExternalLink size={12} aria-hidden />
        </a>
      </figcaption>
    </figure>
  );
}
