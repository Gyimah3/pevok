export type Theme = "light" | "dark" | "system";
const PLACE = "pevok.theme";

export function readTheme(): Theme {
  const kept = localStorage.getItem(PLACE);
  return kept === "light" || kept === "dark" ? kept : "system";
}

export function setTheme(theme: Theme) {
  localStorage.setItem(PLACE, theme);
  document.documentElement.dataset.theme = theme;
}
