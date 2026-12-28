import { useEffect, useState } from "react";
import { clockText } from "../parts";

/** Goes on from what the server said, so the clock on this computer may be wrong. */
export function Clock({ left, since, running }: { left: number; since: number; running: boolean }) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    setNow(Date.now());
    if (!running) return;
    const timer = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(timer);
  }, [since, running]);
  return <>{clockText(left * 1000 - (running ? Math.max(now - since, 0) : 0))}</>;
}

export const Steps = ({ number, of }: { number: number; of: number }) => (
  <div className="steps" role="img" aria-label={`Question ${number} of ${of}`}>
    {Array.from({ length: of }, (_, i) => (
      <i key={i} className={i + 1 < number ? "done" : i + 1 === number ? "now" : ""} />
    ))}
  </div>
);
