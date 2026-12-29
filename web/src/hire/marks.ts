/** Splits an answer into plain and marked words. The server counts whole characters. */
export function pieces(text: string, places: [start: number, end: number][]): [string, boolean][] {
  const letters = Array.from(text);
  const found: [string, boolean][] = [];
  let at = 0;
  const add = (to: number, marked: boolean) => {
    if (to <= at) return;
    const words = letters.slice(at, to).join("");
    const last = found.at(-1);
    if (last?.[1] === marked) last[0] += words;
    else found.push([words, marked]);
    at = to;
  };
  for (const [start, end] of places.toSorted((a, b) => a[0] - b[0])) {
    add(Math.min(start, letters.length), false);
    add(Math.min(end, letters.length), true);
  }
  add(letters.length, false);
  return found;
}

export function shorten(text: string, most = 160): string {
  const letters = Array.from(text.replace(/\s+/g, " ").trim());
  if (letters.length <= most) return letters.join("");
  const cut = letters.slice(0, most + 1).join("");
  const space = cut.lastIndexOf(" ");
  return `${space > most / 2 ? cut.slice(0, space) : letters.slice(0, most).join("")}…`;
}

/** The whole sentence around some words, or sentences when they cross from one to the next. */
export function sentence(text: string, start: number, end: number): string {
  let at = 0;
  let found = "";
  for (const { segment } of new Intl.Segmenter(undefined, { granularity: "sentence" }).segment(
    text,
  )) {
    const next = at + Array.from(segment).length;
    if (next > start && at < end) found += segment;
    at = next;
  }
  return found.trim();
}
