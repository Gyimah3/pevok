import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { Notice } from "./brand";
import { Message } from "./feedback";
import "./style.css";
import { readTheme, setTheme } from "./theme";

// Candidates never download the employer's pages.
const Hire = lazy(() => import("./hire/Hire"));
const Practice = lazy(() => import("./practice/Practice"));
const Start = lazy(() => import("./practice/Start"));
const practising = location.pathname.startsWith("/practice");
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

setTheme(readTheme());

// Opening another invitation in this tab only changes the part after #.
addEventListener("hashchange", () => location.reload());

const key = takeKey();
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {hiring ? (
      <Suspense fallback={<Notice title="Opening Pevok" />}>
        <Hire setupKey={location.pathname === "/hire/setup" ? key : null} />
      </Suspense>
    ) : practising || location.pathname === "/" ? (
      <Suspense fallback={<Notice title="Opening Pevok" />}>
        {practising ? <Practice /> : <Start />}
      </Suspense>
    ) : (
      <App interviewKey={key} />
    )}
    <Message />
  </StrictMode>,
);
