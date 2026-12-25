import { ExternalLink } from "lucide-react";
import { formatCount, safeUrl, timeAgo } from "../data";

const TONE = { positive: "var(--moss)", mixed: "var(--ochre)", negative: "var(--ember)" };

export default function Quote({ quote }) {
  return (
    <figure className="m-0 pl-4" style={{ borderLeft: `3px solid ${TONE[quote.sentiment]}`, borderRadius: 2 }}>
      <blockquote className="m-0 serif text-[1.0625rem] leading-snug">“{quote.text}”</blockquote>
      <figcaption className="mt-1.5 text-xs muted flex flex-wrap gap-x-3 gap-y-1">
        <span className="num">{formatCount(quote.upvotes)} upvotes</span>
        <span>{timeAgo(quote.date)}</span>
        {quote.branch && <span>{quote.branch} branch</span>}
        <a className="link inline-flex items-center gap-1" href={safeUrl(quote.url)} target="_blank" rel="noopener noreferrer">
          View comment <ExternalLink size={12} aria-hidden />
        </a>
      </figcaption>
    </figure>
  );
}
