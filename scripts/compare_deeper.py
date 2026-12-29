"""Tries the certain follow-up on made-up answers: does it dig in the right place, kindly?

    uv run python scripts/compare_deeper.py ollama:qwen3.5:4b --set unseen

The last lines count: a question was asked, it digs where the answer is thinnest, and someone who
does not know gets the easier one. Read the questions themselves too. A person has to judge those.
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

from pevok.ai.chosen import open_lead, own_ai
from pevok.core.config import OwnAISettings
from pevok.db.tables import Event
from pevok.interviews.conductor import Plan, PlanQuestion, Progress
from pevok.interviews.harness import replay
from pevok.providers.chat import company_of

CASES = Path(__file__).parent.parent / "data" / "deeper-cases.json"


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", help="provider:model")
    parser.add_argument("--yes", action="store_true", help="Allow a model that may cost money")
    parser.add_argument("--set", default="unseen", choices=["tuned", "unseen"])
    args = parser.parse_args()
    load_dotenv()
    own = own_ai(OwnAISettings())
    if company_of(args.model, own) != "ollama" and not args.yes:
        parser.error("Remote models require --yes. Nothing was sent.")
    lead = open_lead(args.model, own)
    right: Counter[str] = Counter()
    total: Counter[str] = Counter()
    seconds: list[float] = []
    for case in json.loads(CASES.read_text()):
        if case["set"] != args.set:
            continue
        looking_for = "\n".join(case["looking_for"])
        question = PlanQuestion(id="q", text=case["asked"], looking_for=looking_for, seconds=60)
        plan = Plan(title="Example", company="Example", seconds=600, questions=[question])
        uid = uuid4()
        told = [("question", case["asked"]), ("answer", case["said"])]
        events = [
            Event(
                interview_id=uid,
                seq=seq,
                kind=kind,
                data={"turn": 1, "question_id": "q", "text": text},
            )
            for seq, (kind, text) in enumerate(told, 1)
        ]
        book = replay(uid, plan, Progress(status="thinking", question=0, turn=1), events)
        start = time.monotonic()
        review = book.review(await lead.decide(book.before_model(), book.exchange()))
        seconds.append(time.monotonic() - start)
        record = review.record or {}
        checks = {
            "asked": review.words is not None,
            "easier when they do not know": review.easier == case.get("does_not_know", False),
        }
        if "dig_at" in case:
            checks["right place"] = record.get("asked") in case["dig_at"]
        for name, good in checks.items():
            total[name] += 1
            right[name] += good
        wrong = ", ".join(name for name, good in checks.items() if not good)
        print(case["id"], record.get("why"), "|", review.words or review.blocked, flush=True)
        if wrong:
            print("   WRONG:", wrong)
    print({name: f"{right[name]}/{total[name]}" for name in total}, round(median(seconds), 1), "s")


if __name__ == "__main__":
    asyncio.run(main())
