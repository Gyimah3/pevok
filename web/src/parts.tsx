const PATHS = {
  clock: "M12 20.500a8.500 8.500 0 1 0 0-17 8.500 8.500 0 0 0 0 17zM12 7.500V12l3 2",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  live: "M12 14a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM7.500 16.500a6.500 6.500 0 0 1 0-9M16.500 7.500a6.500 6.500 0 0 1 0 9M4.500 19.500a10.600 10.600 0 0 1 0-15M19.500 4.500a10.600 10.600 0 0 1 0 15",
  hint: "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.500 10.900c.6.5 1 1.200 1 2.100h5c0-.9.4-1.600 1-2.100A6 6 0 0 0 12 3z",
  points: "M5 7l2 2 3-4M13 7h7M5 16l2 2 3-4M13 16h7",
  close: "M6 6l12 12M18 6L6 18",
  plus: "M12 5v14M5 12h14",
  up: "M12 19V5M6 11l6-6 6 6",
  down: "M12 5v14M6 13l6 6 6-6",
  check: "M5 12.500l4.500 4.500L19 7.500",
  lock: "M6 11h12v9H6zM8.500 11V8a3.500 3.500 0 0 1 7 0v3",
  hidden:
    "M3 3l18 18M10 5.200A10 10 0 0 1 12 5c6 0 10 7 10 7a18 18 0 0 1-3 3.700M6.500 6.600A17 17 0 0 0 2 12s4 7 10 7a10 10 0 0 0 5-1.400M9.900 9.900a3 3 0 0 0 4.200 4.200",
  right: "M5 12h14M13 6l6 6-6 6",
  people:
    "M9 11.500a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7zM2.500 20c.4-3.800 3-6 6.500-6s6.100 2.200 6.500 6M16 4.800a3.500 3.500 0 0 1 0 6.400M18 14.600c2 .8 3.200 2.700 3.500 5.400",
  home: "M4 4h7v9H4zM15 4h5v5h-5zM15 13h5v7h-5zM4 17h7v3H4z",
  chat: "M4 5h16v11H10l-4 4v-4H4z",
  settings:
    "M4 7h9M17 7h3M4 17h3M11 17h9M15 9a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM9 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
  find: "M11 17.500a6.500 6.500 0 1 0 0-13 6.500 6.500 0 0 0 0 13zM16 16l4.500 4.500",
  tiles:
    "M4 4h6.500v6.500H4zM13.500 4H20v6.500h-6.500zM4 13.500h6.500V20H4zM13.500 13.500H20V20h-6.500z",
  lines: "M4 6h16M4 12h16M4 18h16",
  list: "M10 6h10M10 12h10M10 18h10M4 5.500L5.500 5v4M4 15.500c1-1 2.500-.6 2.500.5 0 1-2.500 1.600-2.500 3h2.700",
  user: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4.500 20.500c.6-4.200 3.600-6.500 7.500-6.500s6.900 2.300 7.500 6.500",
  out: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
  chevron: "M6 9l6 6 6-6",
  mark: "M7 4h10v16l-5-4-5 4z",
  rise: "M4 19h16M6 15v-3M11 15V9M16 15V5",
  save: "M12 4v11M7 11l5 5 5-5M5 20h14",
  bin: "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13",
  again: "M19 12a7 7 0 1 1-2-5M19 4v4h-4",
  dots: "M12 7a1.6 1.6 0 1 0 0-3.200A1.6 1.6 0 0 0 12 7zM12 13.600a1.6 1.6 0 1 0 0-3.200 1.600 1.600 0 0 0 0 3.200zM12 20.200a1.6 1.6 0 1 0 0-3.200 1.600 1.600 0 0 0 0 3.200z",
  tag: "M4 4h8l8 8-8 8-8-8zM8.500 9a.5.5 0 1 0 0-1 .5.5 0 0 0 0 1z",
  aim: "M12 20.500a8.500 8.500 0 1 0 0-17 8.500 8.500 0 0 0 0 17zM12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z",
};
export type IconName = keyof typeof PATHS;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}

export function Mark() {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path
        d="M3 11.500a9 9 0 1 1 6 8.500v2.500a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1z"
        fill="currentColor"
        stroke="none"
      />
      <circle cx="12" cy="11.500" r="3" fill="#b5afe4" stroke="none" />
    </svg>
  );
}

export const Logo = () => (
  <span className="logo">
    <Mark />
    pevok
  </span>
);

export const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

export function clockText(ms: number): string {
  const seconds = Math.max(0, Math.ceil(ms / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}
