import { useEffect, useState, useSyncExternalStore, type RefObject } from "react";
import { WatchLine } from "./watching";

/** Watches one interview while `on`. The candidate sees a sign for exactly that long. */
export function useWatch(id: string, on = true) {
  const [line] = useState(() => {
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    return new WatchLine(`${scheme}://${location.host}/watch`, id);
  });
  useEffect(() => {
    if (!on) return;
    line.open();
    addEventListener("offline", line.lost);
    addEventListener("online", line.open);
    return () => {
      removeEventListener("offline", line.lost);
      removeEventListener("online", line.open);
      line.close();
    };
  }, [line, on]);
  return [line, useSyncExternalStore(line.subscribe, line.read)] as const;
}

/** Whether a person can see this now: it is on the screen, and the tab is open in front. */
export function useInSight(box: RefObject<HTMLElement | null>): boolean {
  const [near, setNear] = useState(false);
  const [open, setOpen] = useState(!document.hidden);
  useEffect(() => {
    const look = new IntersectionObserver(([seen]) => setNear(seen!.isIntersecting));
    if (box.current) look.observe(box.current);
    const turn = () => setOpen(!document.hidden);
    document.addEventListener("visibilitychange", turn);
    return () => {
      look.disconnect();
      document.removeEventListener("visibilitychange", turn);
    };
  }, [box]);
  return near && open;
}
