import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./style.css";

// Candidates never download the employer's pages.
const Hire = lazy(() => import("./hire/Hire"));
const hiring = location.pathname.startsWith("/hire");
const KEY = hiring ? "pevok.setup" : "pevok.key";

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

const key = takeKey();
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {hiring ? (
      <Suspense>
        <Hire setupKey={location.pathname === "/hire/setup" ? key : null} />
      </Suspense>
    ) : (
      <App interviewKey={key} />
    )}
  </StrictMode>,
);
