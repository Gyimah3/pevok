import {
  useLayoutEffect,
  useRef,
  useState,
  type HTMLAttributes,
  type KeyboardEvent,
  type MouseEvent,
  type RefObject,
} from "react";
import { explain } from "../api";
import { say, Spinner } from "../feedback";
import { Icon, type IconName } from "../parts";
import { noticeSignOut } from "./load";

const EDGE = 12;
const GAP = 6;

/** Opens and closes something from one button. */
export function useOpener() {
  const button = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  // The browser closes it on the way down, before the click arrives. Then the click must not
  // open it again.
  const wasOpen = useRef(false);
  return {
    button,
    open,
    setOpen,
    press: {
      ref: button,
      "aria-expanded": open,
      onPointerDown: () => (wasOpen.current = open),
      onClick: (event: MouseEvent) => {
        // A key press is a click without a count, and closes nothing on the way down.
        setOpen(!open && !(wasOpen.current && event.detail > 0));
      },
    },
  };
}

function place(box: HTMLElement, from: DOMRect) {
  const { offsetWidth: wide, offsetHeight: high } = box;
  const lowest = innerHeight - high - EDGE;
  const above = from.top - GAP - high;
  let top = from.bottom + GAP;
  if (top > lowest) top = above >= EDGE ? above : Math.max(EDGE, lowest);
  box.style.top = `${top}px`;
  box.style.left = `${Math.max(EDGE, Math.min(from.right - wide, innerWidth - wide - EDGE))}px`;
}

/**
 * A small box over the page, beside the button that opened it. The browser closes it on Escape,
 * with the keyboard back on the button, and on a press anywhere else.
 */
export function Pop({
  button,
  onClose,
  ...rest
}: HTMLAttributes<HTMLDivElement> & {
  button: RefObject<HTMLButtonElement | null>;
  onClose: () => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const stops = () => [...box.current!.querySelectorAll<HTMLElement>("a[href], button")];
  useLayoutEffect(() => {
    const at = box.current!;
    const from = button.current!;
    // Safari does not do this on a press, and the browser gives the keyboard back to this.
    from.focus({ preventScroll: true });
    if (!at.matches(":popover-open")) at.showPopover();
    const start = from.getBoundingClientRect();
    place(at, start);
    stops()[0]?.focus({ preventScroll: true });
    const close = () => at.hidePopover();
    // The last bit of an earlier scroll is no reason to close it.
    const scrolled = () => {
      if (Math.abs(from.getBoundingClientRect().top - start.top) > 24) close();
    };
    addEventListener("scroll", scrolled, true);
    addEventListener("resize", close);
    return () => {
      removeEventListener("scroll", scrolled, true);
      removeEventListener("resize", close);
    };
  }, [button]);
  function move(event: KeyboardEvent) {
    const all = stops();
    const now = all.indexOf(document.activeElement as HTMLElement);
    const next = {
      ArrowDown: now + 1,
      ArrowRight: now + 1,
      ArrowUp: now - 1,
      ArrowLeft: now - 1,
      Home: 0,
      End: all.length - 1,
    }[event.key];
    if (next !== undefined) {
      event.preventDefault();
      all[(next + all.length) % all.length]!.focus();
    }
    // One step on from the button, as if the menu had not been there.
    if (event.key === "Tab" && rest.role === "menu") box.current!.hidePopover();
  }
  return (
    <div
      {...rest}
      ref={box}
      popover="auto"
      className="menu"
      onToggle={(event) => event.newState === "closed" && onClose()}
      onKeyDown={move}
    />
  );
}

export interface Item {
  name: string;
  icon: IconName;
  /** Deletes something. Stands apart from the others. */
  bad?: boolean;
  /** What to say when it worked. */
  done?: string;
  run: () => void | Promise<unknown>;
}

/** Three dots with what is seldom needed. */
export function More({ of, items }: { of: string; items: Item[] }) {
  const { button, open, setOpen, press } = useOpener();
  const [busy, setBusy] = useState(false);
  async function choose({ run, done }: Item) {
    button.current?.focus();
    setOpen(false);
    const work = run();
    if (!work) return;
    setBusy(true);
    try {
      await work.catch(noticeSignOut);
      if (done) say(done);
    } catch (error) {
      say(explain(error), true);
    }
    setBusy(false);
  }
  return (
    <>
      <button
        type="button"
        className="dots"
        {...press}
        // Not disabled while it works, because that would take the keyboard away from it.
        onClick={(event) => busy || press.onClick(event)}
        aria-haspopup="menu"
        aria-label={`More for ${of}`}
        aria-busy={busy || undefined}
      >
        {busy ? <Spinner /> : <Icon name="dots" />}
      </button>
      {open && (
        <Pop
          button={button}
          onClose={() => setOpen(false)}
          role="menu"
          aria-label={`More for ${of}`}
        >
          {items.map((item, i) => (
            <button
              key={item.name}
              type="button"
              role="menuitem"
              tabIndex={-1}
              className={item.bad ? `bad${i ? " apart" : ""}` : undefined}
              onClick={() => void choose(item)}
            >
              <Icon name={item.icon} />
              {item.name}
            </button>
          ))}
        </Pop>
      )}
    </>
  );
}
