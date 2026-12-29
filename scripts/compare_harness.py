"""Compares follow-ups with and without the lead, on made-up answers with known gaps.

    uv run python scripts/compare_harness.py ollama:qwen3.5:4b --set unseen

The same facts are told fluently, with hesitation and in simple words. Only the facts may count.
"""

import argparse
import asyncio
import json
import time
from collections import Counter
from pathlib import Path
from statistics import median
from uuid import uuid4

from dotenv import load_dotenv

from pevok.ai.chosen import open_follow_ups, open_lead, own_ai
from pevok.ai.use import Meter
from pevok.core.config import OwnAISettings
from pevok.db.tables import Event
from pevok.interviews.conductor import Important, Plan, PlanQuestion, Progress
from pevok.interviews.evidence import points
from pevok.interviews.harness import Notebook, replay
from pevok.providers.chat import company_of

SETS = ["tuned", "checked", "unseen", "named", "named-unseen"]
CASES = Path(__file__).parent.parent / "data" / "follow-up-cases.json"


def after_one_answer(question: PlanQuestion, said: str) -> Notebook:
    uid = uuid4()
    # What matters most is elsewhere, so here a complete answer needs no follow-up.
    # `compare_deeper.py` looks at the questions that hold what matters most.
    other = question.model_copy(update={"id": "other", "required": False})
    plan = Plan(
        title="Example",
        company="Example",
        seconds=120,
        questions=[question, other],
        important=[Important(question="other", point=points(question.looking_for)[0])],
    )
    events = [
        Event(interview_id=uid, seq=seq, kind=kind, data=dict(turn=1, question_id="q", text=text))
        for seq, (kind, text) in enumerate([("question", question.text), ("answer", said)], 1)
    ]
    return replay(uid, plan, Progress(status="thinking", question=0, turn=1, used=10), events)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", help="provider:model")
    parser.add_argument("--yes", action="store_true", help="Allow a model that may cost money")
    parser.add_argument("--set", default="unseen", choices=SETS)
    parser.add_argument("--path", default="lead", choices=["lead", "baseline"])
    args = parser.parse_args()
    load_dotenv()
    own = own_ai(OwnAISettings())
    if company_of(args.model, own) != "ollama" and not args.yes:
        parser.error("Remote models require --yes. Nothing was sent.")
    lead, baseline = open_lead(args.model, own), open_follow_ups(args.model, own)
    right: Counter[str] = Counter()
    exact: Counter[str] = Counter()
    total: Counter[str] = Counter()
    seconds: list[float] = []
    for role in json.loads(CASES.read_text()):
        if role["set"] != args.set:
            continue
        question = PlanQuestion(
            id="q", text=role["asked"], looking_for="\n".join(role["looking_for"]), seconds=60
        )
        for kind, answer in role["answers"].items():
            book, meter, blocked = after_one_answer(question, answer["said"]), Meter(), None
            found: set[int] = set()
            start = time.monotonic()
            try:
                if args.path == "lead":
                    focus = book.before_model()
                    review = book.review(await lead.decide(focus, book.exchange(), [meter]))
                    words, blocked = review.words, review.blocked
                    found = {c["point"] for c in (review.record or {"covered": []})["covered"]}
                else:
                    words = await baseline.suggest(question, book.exchange(), [meter])
            except Exception as error:  # A failed call is a result too.
                words, blocked = None, type(error).__name__
            seconds.append(time.monotonic() - start)
            good = not blocked and bool(words) == bool(answer["missing"])
            right[kind] += good
            total[kind] += 1
            same = found == set(book.points()) - set(answer["missing"])
            exact[kind] += same
            mark = "ok " if good else "BAD"
            proof = "" if same or args.path != "lead" else f"| proof for {sorted(found)}, wrong"
            print(mark, role["role"], kind, "|", blocked or words or "move on", proof, flush=True)
    print("asked when needed:", {kind: f"{right[kind]}/{total[kind]}" for kind in total})
    if args.path == "lead":
        print("every point right:", {kind: f"{exact[kind]}/{total[kind]}" for kind in total})
    print(round(median(seconds), 2), "s")


if __name__ == "__main__":
    asyncio.run(main())
