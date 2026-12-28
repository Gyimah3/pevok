import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./style.css";

const KEY = "pevok.key";

/** Takes the key out of the address, so it is not left in the history or a screenshot. */
function takeKey(): string | null {
  const given = location.hash.slice(1);
  if (given) {
    if (given !== sessionStorage.getItem(KEY)) sessionStorage.clear();
    sessionStorage.setItem(KEY, given);
    history.replaceState(null, "", location.pathname);
  }
  return sessionStorage.getItem(KEY);
}

// Opening another invitation in this tab only changes the part after #.
addEventListener("hashchange", () => location.reload());

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App interviewKey={takeKey()} />
  </StrictMode>,
);
