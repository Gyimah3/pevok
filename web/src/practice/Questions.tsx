import { useState } from "react";
import { Loading } from "../feedback";
import { Choices, Do, Find, go, Page, Pickr, Problem } from "../inside/parts";
import { Icon, plural } from "../parts";
import { Checks } from "./Asking";
import {
  ANY_KIND,
  KINDS,
  LEVELS,
  pageOf,
  start,
  useLoad,
  type Bank,
  type BankQuestion,
  type Overview,
} from "./client";

const STATUS = [
  ["", "Any status"],
  ["new", "Not tried yet"],
  ["done", "Tried"],
] as const;
const MINUTES_EACH = 200 / 60;

export function Questions() {
  const bank = useLoad<Bank>("/questions");
  const overview = useLoad<Overview>("/overview");
  const [find, setFind] = useState("");
  const [kind, setKind] = useState("");
  const [status, setStatus] = useState("");
  const [level, setLevel] = useState<number>(0);
  const [open, setOpen] = useState<string | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const tried = new Set(overview.data?.tried);
  const words = find.trim().toLowerCase();
  const matches = (q: BankQuestion) =>
    `${q.texts[level]} ${q.skill} ${KINDS[q.kind][0]}`.toLowerCase().includes(words) &&
    (!kind || q.kind === kind) &&
    (!status || (status === "done") === tried.has(q.id));
  const found = bank.data?.questions.filter(matches);
  const practise = async (question_ids: string[]) =>
    go(
      pageOf(
        await start({
          title: question_ids.length === 1 ? "One question" : "Chosen questions",
          level,
          question_ids,
        }),
      ),
    );
  const ready = bank.data && overview.data;
  return (
    <Page path={[["Questions"]]}>
      <h1>Questions</h1>
      {picked.length > 0 && (
        <div className="card basket" role="region" aria-label="Chosen questions">
          <span className="sp">
            {plural(picked.length, "question")}, about {Math.round(picked.length * MINUTES_EACH)}{" "}
            min
          </span>
          <button className="b g" onClick={() => setPicked([])}>
            Clear
          </button>
          <Do className="b p" doing="Starting" work={() => practise(picked)}>
            {picked.length === 1 ? "Practise It" : "Practise Them"}
          </Do>
        </div>
      )}
      <div className="bar2">
        <Find label="Search questions" value={find} onChange={setFind} />
        <Pickr label="Kind" value={kind} options={ANY_KIND} onChange={setKind} />
        <Pickr label="Status" value={status} options={STATUS} onChange={setStatus} />
      </div>
      <div className="fld">
        <span aria-hidden="true">Written for</span>
        <Choices label="Written for" options={LEVELS} value={level} onChange={setLevel} />
      </div>
      <Problem text={bank.problem ?? overview.problem} />
      {!ready && !bank.problem && !overview.problem && <Loading rows={6} />}
      {ready && found && (
        <div className="stack tight">
          <p className="s" role="status">
            {plural(found.length, "question")}
          </p>
          {found.length ? (
            <div className="card people">
              {found.map((q) => {
                const shown = open === q.id;
                const on = picked.includes(q.id);
                return (
                  <div key={q.id} className="bq">
                    <div className="line">
                      <button
                        className="opens"
                        aria-expanded={shown}
                        onClick={() => setOpen(shown ? null : q.id)}
                      >
                        <Icon name="chevron" />
                        <span className="sp">
                          {q.texts[level]}
                          <small>
                            {KINDS[q.kind][0]}, {q.skill.toLowerCase()}
                            {tried.has(q.id) && <span className="small">, tried</span>}
                          </small>
                        </span>
                      </button>
                      {tried.has(q.id) && <span className="tag mo">Tried</span>}
                      <button
                        className="b"
                        aria-pressed={on}
                        aria-label={`${on ? "Remove" : "Add"}: ${q.texts[level]}`}
                        onClick={() =>
                          setPicked(on ? picked.filter((id) => id !== q.id) : [...picked, q.id])
                        }
                      >
                        {on && <Icon name="check" />}
                        {on ? "Added" : "Add"}
                      </button>
                    </div>
                    {shown && (
                      <div className="more">
                        <small>A good answer shows</small>
                        <Checks checks={q.checks.map((key) => bank.data!.checks[key]!)} />
                        <div>
                          <Do className="b p" doing="Starting" work={() => practise([q.id])}>
                            Practise Now
                          </Do>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="card none">
              <h2>No questions match</h2>
              <button
                className="b"
                onClick={() => {
                  setFind("");
                  setKind("");
                  setStatus("");
                }}
              >
                Clear Search and Filters
              </button>
            </div>
          )}
        </div>
      )}
    </Page>
  );
}
