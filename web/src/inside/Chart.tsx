import type { CSSProperties } from "react";

export interface Bar {
  count: number;
  /** Under the bar. */
  below: string;
  /** The whole fact, for the pointer and for screen readers. */
  words: string;
}

export function Chart({ name, bars, look = "" }: { name: string; bars: Bar[]; look?: string }) {
  const most = Math.max(1, ...bars.map((b) => b.count));
  let step = 1;
  for (let n = 0; most / step > 4; n++) step *= n % 3 === 1 ? 2.5 : 2;
  const top = Math.ceil(most / step) * step;
  const every = Math.ceil(bars.length / 7);
  return (
    <div className="plot">
      {Array.from({ length: top / step + 1 }, (_, i) => (
        <div
          key={i}
          className="y"
          data-n={i * step}
          style={{ bottom: `${((i * step) / top) * 100}%` }}
          aria-hidden="true"
        />
      ))}
      <ol className={`cols ${look}`} aria-label={name}>
        {bars.map(({ count, below, words }, i) => (
          <li
            key={i}
            className={`col${i < 2 ? " l" : i > bars.length - 3 ? " r" : ""}`}
            tabIndex={count ? 0 : -1}
            aria-label={words}
            data-tip={words}
            style={{ "--h": `${(count / top) * 100}%` } as CSSProperties}
          >
            {count > 0 && <i />}
            {i % every === 0 && (
              <span className={(i / every) % 2 ? "second" : undefined} aria-hidden="true">
                {below}
              </span>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}
