import argparse
import asyncio
import hashlib
import json
import sys
from datetime import UTC, datetime, timedelta
from importlib.metadata import version
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import async_sessionmaker

from pevok.accounts.accounts import (
    Refused,
    Side,
    invite_employer,
    remove_account,
    reset_practice,
)
from pevok.ai.chosen import ChosenAI, own_ai
from pevok.api.app import create_app, run_jobs
from pevok.benchmark.data import load_items, save_items
from pevok.benchmark.report import describe
from pevok.benchmark.run import Verdict, benchmark, calls_needed
from pevok.benchmark.sheet import add_scores, write_sheet
from pevok.core.config import OwnAISettings, Settings
from pevok.core.email import clean_email
from pevok.db.engine import make_engine
from pevok.interviews.access import new_interview
from pevok.interviews.conductor import Plan
from pevok.providers.chat import ignored_settings, open_model
from pevok.scoring.engine import VOTES, ScoringFailed
from pevok.scoring.judge import ModelJudge

MAX_MESSAGE_BYTES = 256 * 1024
NOT_RUN = 3
EXIT = {Verdict.PASS: 0, Verdict.STOP: 1, Verdict.NOT_ENOUGH: 2}


async def _work(settings: Settings, tasks: int) -> None:
    engine = make_engine(settings.database_url)
    try:
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        await run_jobs(sessions, ChosenAI(sessions, settings), tasks)
    finally:
        await engine.dispose()


async def _new_interview(settings: Settings, plan: Plan, hours: float, email: str) -> None:
    engine = make_engine(settings.database_url)
    async with async_sessionmaker(engine).begin() as db:
        interview_id, key = await new_interview(
            db, plan, timedelta(hours=hours), email, keep_days=settings.keep_days
        )
    await engine.dispose()
    print(f"interview {interview_id}\nlink      {settings.public_url}/interview#{key}")


async def _reset_sign_in(settings: Settings, side: Side, email: str) -> bool:
    engine = make_engine(settings.database_url)
    async with async_sessionmaker(engine).begin() as db:
        found = await remove_account(db, side, email)
    await engine.dispose()
    return found


async def _reset_practice(settings: Settings, email: str) -> int:
    engine = make_engine(settings.database_url)
    async with async_sessionmaker(engine).begin() as db:
        password = await reset_practice(db, email)
    await engine.dispose()
    if password is None:
        print("There is no such account.")
        return 1
    print("Their answers are safe. They can sign in with this password, then change it:")
    print(password)
    return 0


async def _add_employer(settings: Settings, email: str) -> int:
    engine = make_engine(settings.database_url)
    try:
        async with async_sessionmaker(engine).begin() as db:
            key = await invite_employer(db, email)
    except Refused:
        print("This person already has an account.")
        print(f"Lost sign-in? First run: pevok reset-sign-in --employer {email}")
        return 1
    finally:
        await engine.dispose()
    print("Open this private link within 24 hours. It works once.")
    print(f"{settings.public_url}/hire/setup#{key}")
    return 0


def _bench(args: argparse.Namespace) -> int:
    items = load_items(args.data)
    calls = calls_needed(items, args.repeats)
    print(f"{len(items)} answers x {args.repeats} repeats x {VOTES} opinions = {calls} calls")
    print(f"Model: {args.model}")
    if not args.yes:
        print("Nothing was sent. The candidates' words go to this model, and it may cost money.")
        print("Add --yes to go ahead.")
        return NOT_RUN
    model = open_model(args.model, own_ai(OwnAISettings()))
    try:
        result = benchmark(ModelJudge(model), items, args.repeats)
    except ScoringFailed as error:
        print(f"The model could not score the first answer, so the run stopped.\n{error.__cause__}")
        return NOT_RUN
    report = {
        "model": args.model,
        "pevok": version("pevok"),
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "data_sha256": hashlib.sha256(args.data.read_bytes()).hexdigest(),
        "repeats": args.repeats,
        **result.model_dump(mode="json"),
    }
    print(describe(result))
    if args.out:
        args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"Saved to {args.out}")
    return EXIT[result.verdict]


def main() -> int:
    parser = argparse.ArgumentParser(prog="pevok")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="start the web server")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8700)
    new = commands.add_parser("new-interview", help="make one interview and its secret key")
    new.add_argument("plan", type=Path, help="the questions, like data/sample-interview.json")
    new.add_argument("--email", type=clean_email, required=True, help="the candidate's email")
    new.add_argument("--hours", type=float, default=24)
    employer = commands.add_parser("add-employer", help="make a link to create an employer account")
    employer.add_argument("email", type=clean_email)
    reset = commands.add_parser(
        "reset-sign-in", help="let someone who lost their password or phone sign up again"
    )
    whose = reset.add_mutually_exclusive_group()
    whose.add_argument("--employer", action="store_true", help="an employer, not a candidate")
    whose.add_argument("--practice", action="store_true", help="someone who practises")
    reset.add_argument("email", type=clean_email)
    work = commands.add_parser("worker", help="run only the saved jobs, on another machine")
    work.add_argument("--tasks", type=int, default=8)
    sheet = commands.add_parser("sheet", help="make a spreadsheet for one person to score")
    sheet.add_argument("data", type=Path)
    sheet.add_argument("out", type=Path)
    add = commands.add_parser("add-scores", help="add one person's filled spreadsheet to the data")
    add.add_argument("data", type=Path)
    add.add_argument("person", help="a made-up name, such as person1")
    add.add_argument("sheet", type=Path)
    bench = commands.add_parser("bench", help="compare an AI model with two people")
    bench.add_argument("data", type=Path)
    bench.add_argument("--model", required=True, help="provider:model")
    bench.add_argument("--repeats", type=int, default=5)
    bench.add_argument("--out", type=Path, help="save the full result here")
    bench.add_argument("--yes", action="store_true", help="really send the answers to the model")
    args = parser.parse_args()
    load_dotenv(".env")  # The AI libraries read their keys from the environment, not from Settings.

    try:
        match args.command:
            case "bench":
                return _bench(args)
            case "sheet":
                write_sheet(load_items(args.data), args.out)
                return 0
            case "add-scores":
                save_items(add_scores(load_items(args.data), args.person, args.sheet), args.data)
                return 0
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        return NOT_RUN

    settings = Settings()  # type: ignore[call-arg]  # Read from the environment.
    if args.command in ("serve", "worker"):
        # Say now what cannot work, not during an interview.
        for warning in ignored_settings(own_ai(settings)):
            print(f"Warning: {warning}", file=sys.stderr)
        if settings.model:
            open_model(settings.model, own_ai(settings))
    if args.command == "serve":
        uvicorn.run(
            create_app(settings),
            host=args.host,
            port=args.port,
            ws_max_size=MAX_MESSAGE_BYTES,
            # Notice a lost connection within 10 seconds.
            ws_ping_interval=5,
            ws_ping_timeout=5,
        )
    elif args.command == "worker":
        asyncio.run(_work(settings, args.tasks))
    elif args.command == "add-employer":
        return asyncio.run(_add_employer(settings, args.email))
    elif args.command == "reset-sign-in" and args.practice:
        return asyncio.run(_reset_practice(settings, args.email))
    elif args.command == "reset-sign-in":
        side: Side = "employer" if args.employer else "candidate"
        found = asyncio.run(_reset_sign_in(settings, side, args.email))
        print("Done. They can create a new account." if found else "There is no such account.")
    else:
        plan = Plan.model_validate_json(args.plan.read_text(encoding="utf-8"))
        asyncio.run(_new_interview(settings, plan, args.hours, args.email))
    return 0
