// The plate meter: rank in the middle, the rim coloured by how people felt.
const R = 30;
const C = 2 * Math.PI * R;

export default function Plate({ rank, positive = 0, mixed = 0, negative = 0, size = 76, breathe = false }) {
  const total = positive + mixed + negative || 1;
  const parts = [
    { n: positive, color: "var(--moss)" },
    { n: mixed, color: "var(--ochre)" },
    { n: negative, color: "var(--ember)" },
  ];
  let offset = 0;
  return (
    <svg
      viewBox="0 0 76 76"
      width={size}
      height={size}
      className={breathe ? "breathe" : undefined}
      role="img"
      aria-label={`Rank ${rank}: ${positive} positive, ${mixed} mixed, ${negative} negative`}
    >
      <circle cx="38" cy="38" r="36" fill="var(--sand)" />
      <circle cx="38" cy="38" r={R} fill="none" stroke="var(--oat)" strokeWidth="6" />
      {parts.map(({ n, color }, i) => {
        const len = (n / total) * C;
        const el = (
          <circle
            key={i}
            cx="38"
            cy="38"
            r={R}
            fill="none"
            stroke={color}
            strokeWidth="6"
            strokeDasharray={`${len} ${C - len}`}
            strokeDashoffset={-offset}
            transform="rotate(-90 38 38)"
          />
        );
        offset += len;
        return n ? el : null;
      })}
      <circle cx="38" cy="38" r="22" fill="var(--card)" />
      <text
        x="38"
        y="39"
        textAnchor="middle"
        dominantBaseline="middle"
        fontFamily="var(--serif)"
        fontWeight="600"
        fontSize={rank > 99 ? 15 : 20}
        fill={rank <= 3 ? "var(--terracotta)" : "var(--ink)"}
      >
        {rank}
      </text>
    </svg>
  );
}
