import { createContext, useContext, useState, type ReactNode } from "react";
import { Icon, Logo } from "./parts";

/** The company a candidate is talking to. Empty on the employer's own pages. */
export interface Company {
  name: string;
  logo: string | null;
}
export const Brand = createContext<Company | null>(null);

/** The company's logo, or its first letter when it has none. */
export const Badge = ({ name, logo, onWide }: Company & { onWide?: (wide: boolean) => void }) =>
  logo ? (
    <img
      className="badge"
      src={logo}
      alt=""
      onLoad={({ currentTarget: at }) => onWide?.(at.naturalWidth > at.naturalHeight * 1.9)}
    />
  ) : (
    <span className="badge" aria-hidden="true">
      {[...name.trim()][0]?.toUpperCase()}
    </span>
  );

/** A wide logo spells the name already, so the words are then only for screen readers. */
export function BrandName(company: Company) {
  const [wide, setWide] = useState(false);
  return (
    <span className="brand">
      <Badge {...company} onWide={setWide} />
      <b className={wide && company.logo ? "hide" : undefined}>{company.name}</b>
    </span>
  );
}

export function Top({ about }: { about?: string }) {
  const company = useContext(Brand);
  return (
    <header>
      {company ? <BrandName {...company} /> : <Logo />}
      {about && <span className="about">{about}</span>}
    </header>
  );
}

/** Says whose tool this is, once the company has taken the top of the page. */
export const MadeWith = () =>
  useContext(Brand) && (
    <footer className="made">
      Interviews by <Logo />
    </footer>
  );

/** One calm message in the middle of the page. */
export function Notice({
  title,
  above,
  done = false,
  children,
}: {
  title: string;
  above?: string;
  /** Shows a tick: something worked. */
  done?: boolean;
  children?: ReactNode;
}) {
  return (
    <main className="solo sky">
      <Top about={above} />
      <div className="end">
        {done && (
          <div className="seal">
            <Icon name="check" />
          </div>
        )}
        <h1>{title}</h1>
        {children}
      </div>
      <MadeWith />
    </main>
  );
}
