import { useEffect, useState } from "react";
import { clockText } from "../parts";

/**
 * Goes on from what the server said, so the clock on this computer may be wrong.
 * When it stops, it stays at what it showed.
 */
export function Clock({ left, since, running }: { left: number; since: number; running: boolean }) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (!running) return;
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(timer);
  }, [since, running]);
  return <>{clockText(left * 1000 - Math.max(now - since, 0))}</>;
}

export const Steps = ({ number, of }: { number: number; of: number }) => (
  <div className="steps" role="img" aria-label={`Question ${number} of ${of}`}>
    {Array.from({ length: of }, (_, i) => (
      <i key={i} className={i + 1 < number ? "done" : i + 1 === number ? "now" : ""} />
    ))}
  </div>
);
