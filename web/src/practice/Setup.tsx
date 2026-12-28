import { useState, type ReactNode } from "react";
import { Choices, Do, go, Page } from "../inside/parts";
import { Icon, plural } from "../parts";
import { EXAMPLE_JOB, KINDS, LEVELS, pageOf, start, type Kind } from "./client";
import { kindsFor } from "./job";

/** The server uses the same number: practice/run.py. */
const SECONDS_EACH = 200;
const EACH_KIND = 5;

const Field = ({ name, children }: { name: string; children: ReactNode }) => (
  <div className="fld">
    <span aria-hidden="true">{name}</span>
    {children}
  </div>
);

export function Setup() {
  const [title, setTitle] = useState(
    () => new URLSearchParams(location.search).get("job")?.slice(0, 80) ?? "",
  );
  const [level, setLevel] = useState<number>(0);
  const [chosen, setChosen] = useState<Kind[] | null>(null);
  const [minutes, setMinutes] = useState<number>(10);
  const [real, setReal] = useState("kind");
  const [missing, setMissing] = useState(false);
  // Until someone picks, the job decides.
  const kinds = chosen ?? kindsFor(title);
  const count = Math.min(
    Math.max(1, Math.floor((minutes * 60) / SECONDS_EACH)),
    kinds.length * EACH_KIND,
  );
  const begin = async () => {
    if (!title.trim()) {
      setMissing(true);
      document.getElementById("title")?.focus();
      return;
    }
    go(pageOf(await start({ title, level, kinds, minutes, real: real === "real" })), true);
  };
  return (
    <Page path={[["Home", "/practice"], ["New practice"]]}>
      <div className="head">
        <h1>New practice</h1>
      </div>
      <div className="read">
        <section className="card sec setup">
          <div>
            <label className="f">
              Job title
              <input
                id="title"
                maxLength={80}
                autoComplete="off"
                value={title}
                placeholder={EXAMPLE_JOB}
                autoFocus={!title}
                aria-describedby={missing ? "notitle" : undefined}
                onChange={(e) => {
                  setTitle(e.target.value);
                  setMissing(false);
                }}
              />
            </label>
            {missing && (
              <p id="notitle" className="bad" role="alert">
                Write a job first.
              </p>
            )}
          </div>
          <Field name="Years of experience">
            <Choices
              label="Years of experience"
              options={LEVELS}
              value={level}
              onChange={setLevel}
            />
          </Field>
          <Field name="What do you want to practise? Pick one or more">
            <div className="chips" role="group" aria-label="What do you want to practise?">
              {(Object.keys(KINDS) as Kind[]).map((kind) => {
                const on = kinds.includes(kind);
                return (
                  <button
                    key={kind}
                    className="chip"
                    aria-pressed={on}
                    // One always stays, because a practice needs questions.
                    disabled={on && kinds.length === 1}
                    onClick={() =>
                      setChosen(on ? kinds.filter((k) => k !== kind) : [...kinds, kind])
                    }
                  >
                    <Icon name={KINDS[kind][1]} />
                    {KINDS[kind][0]}
                  </button>
                );
              })}
            </div>
          </Field>
          <Field name="How long">
            <Choices
              label="How long"
              options={[5, 10, 20, 30].map((n) => [n, `${n} min`] as const)}
              value={minutes}
              onChange={setMinutes}
            />
          </Field>
          <Field name="How close to the real thing">
            <Choices
              label="How close to the real thing"
              options={[
                ["kind", "Kind: hints, pauses, second tries"],
                ["real", "Like the real one"],
              ]}
              value={real}
              onChange={setReal}
            />
          </Field>
        </section>
        <aside className="stack stick">
          <section className="card box">
            <h2>Time</h2>
            <div className="time" aria-hidden="true">
              {Array.from({ length: count }, (_, i) => (
                <i key={i} style={{ flex: 1 }} />
              ))}
            </div>
            <p className="m">
              {plural(count, "question")} in {minutes} min.{" "}
              {real === "real"
                ? "One try each, and it ends when the clock does."
                : "The clock never cuts you off."}
            </p>
            <p className="s">
              They come from Pevok's own questions. Ones you have not answered come first.
            </p>
          </section>
          <Do className="b p wide" doing="Starting" work={begin}>
            Start Practice
          </Do>
        </aside>
      </div>
    </Page>
  );
}
