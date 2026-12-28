import type { ReactNode } from "react";
import { Top } from "../brand";
import { Icon } from "../parts";
import "./practice.css";

/** The first page of a server that offers both sides. */
export default function Start() {
  return (
    <main className="solo sky">
      <Top />
      <div className="start">
        <h1>Are you hiring, or practising?</h1>
        <div className="ways">
          <Way href="/hire" title="I am hiring" about="Write an interview and read the answers">
            {[
              ["Priya Raman", "To review"],
              ["Noah Bennett", "To review"],
              ["Omar Haddad", "Moved forward"],
            ].map(([name, state]) => (
              <span key={name} className="mini">
                <span>{name}</span>
                <span className={`tag ${state === "To review" ? "li" : "mo"}`}>{state}</span>
              </span>
            ))}
          </Way>
          <Way
            href="/practice"
            title="I want to practise"
            about="Get ready for an interview. Employers do not see it"
            className="dawn"
          >
            <span className="bub">Tell me about a mistake you made and what you did next.</span>
            <span className="bub mine">
              I sent last month's price list to forty shops. I called the ten biggest the same
              morning.
            </span>
          </Way>
        </div>
      </div>
    </main>
  );
}

function Way({
  href,
  title,
  about,
  className = "",
  children,
}: {
  href: string;
  title: string;
  about: string;
  className?: string;
  /** A small picture of what is behind it, only for the eye. */
  children: ReactNode;
}) {
  return (
    <a className={`card way ${className}`} href={href} aria-label={`${title}. ${about}`}>
      <span className="top">
        <span>
          <strong>{title}</strong>
          <span className="m">{about}</span>
        </span>
        <span className="to">
          <Icon name="right" />
        </span>
      </span>
      <span className="look" aria-hidden="true">
        {children}
      </span>
    </a>
  );
}
