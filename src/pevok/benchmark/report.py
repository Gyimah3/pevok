from pevok.benchmark.run import Result, Verdict

HEADLINE = {
    Verdict.PASS: "PASS",
    Verdict.STOP: "STOP: do not use this model for hiring",
    Verdict.NOT_ENOUGH: "NOT ENOUGH PROOF YET",
}


def _number(value: float | None) -> str:
    return "not known" if value is None else f"{value:.2f}"


def _percent(value: float | None) -> str:
    return "not known" if value is None else f"{value:.0%}"


def describe(result: Result) -> str:
    lines = [
        HEADLINE[result.verdict],
        result.why,
        "",
        f"People agree with each other   {_number(result.human_human)}  (1 is perfect, 0 is luck)",
        f"AI agrees with people          {_number(result.ai_human)}",
        f"Same score every time          {_percent(result.same_every_time)}",
        f"No real quote as proof         {_percent(result.no_proof)}",
        f"Needs a person to check        {_percent(result.needs_review)}",
        f"Interviews scored by two       {result.interviews}",
    ]
    for kind, (moved, total) in sorted(result.variants.items()):
        lines.append(f"Scores moved by {kind:<14} {moved} of {total}")
    return "\n".join(lines)
