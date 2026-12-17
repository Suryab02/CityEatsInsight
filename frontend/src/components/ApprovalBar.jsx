export default function ApprovalBar({ positive, mixed, negative }) {
  const total = positive + mixed + negative || 1;
  const pct = (n) => `${(n / total) * 100}%`;
  return (
    <div
      className="bar"
      role="img"
      aria-label={`${positive} positive, ${mixed} mixed, ${negative} negative comments`}
    >
      <span className="pos" style={{ width: pct(positive) }} />
      <span className="mix" style={{ width: pct(mixed) }} />
      <span className="neg" style={{ width: pct(negative) }} />
    </div>
  );
}
