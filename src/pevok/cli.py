import argparse
import asyncio
import getpass
import hashlib
import json
import os
import re
import signal
import sys
import tempfile
import warnings
from datetime import UTC, datetime, timedelta
from importlib.metadata import version
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import async_sessionmaker

from pevok.accounts.accounts import (
    Refused,
    Side,
    invite_employer,
    remove_account,
    reset_practice,
)
from pevok.ai.chosen import ChosenAI, LimitReached, own_ai
from pevok.ai.credentials import saved, server_key
from pevok.api.app import create_app, run_jobs
from pevok.benchmark.data import load_items, save_items
from pevok.benchmark.report import describe
from pevok.benchmark.run import Verdict, benchmark, calls_needed
from pevok.benchmark.sheet import add_scores, write_sheet
from pevok.core.config import OwnAISettings, Settings
from pevok.core.email import clean_email
from pevok.db.engine import Sessions, make_engine
from pevok.interviews.access import new_interview
from pevok.interviews.company import Choices, choices, choose
from pevok.interviews.conductor import Plan
from pevok.providers import catalog
from pevok.providers.chat import PROVIDERS, cloud_elsewhere, ignored_settings, open_model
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


def write_settings(path: Path, updates: dict[str, str]) -> None:
    """Replace the file in one rename. The temporary file starts private."""
    if any(not value.isprintable() or "${" in value for value in updates.values()):
        raise ValueError("Use a single line without variable references.")
    before = path.read_text() if path.exists() else ""
    remove = re.compile(r"^\s*(?:export\s+)?(" + "|".join(map(re.escape, updates)) + r")\s*=")
    lines = [line for line in before.splitlines() if not remove.match(line)]
    for name, value in updates.items():
        escaped = value.replace("\\", "\\\\").replace("'", "\\'")
        lines.append(f"{name}='{escaped}'")
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        try:
            out.write("\n".join(lines) + "\n")
            out.flush()
            os.fsync(out.fileno())
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def prompt(text: str, *, secret: bool = False) -> str:
    # asyncio normally schedules cancellation for the next await. A terminal read
    # blocks that await, so use the ordinary Ctrl-C handler during the read.
    previous = signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        if not secret:
            return input(text)
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            return getpass.getpass(text)
    finally:
        signal.signal(signal.SIGINT, previous)


def yes(question: str) -> bool:
    return prompt(question + " [y/N] ").strip().lower() in {"y", "yes"}


async def connect(settings: Settings, sessions: Sessions, path: Path) -> int:
    async with sessions() as db:
        current = await choices(db, settings)
        keys = await saved(db, settings)
    if current.model and not yes(f"Replace the main AI ({current.model})?"):
        return 0
    local = await catalog.discover("ollama", "", None)
    ids = list(PROVIDERS)
    for i, provider in enumerate(ids, 1):
        found = "key set" if server_key(settings, provider) or provider in keys else ""
        if provider == "ollama":
            found = {
                "stopped": "open Ollama",
                "not_found": "open or install at https://ollama.com",
                "empty": "running, no models",
                "ready": "running",
            }.get(local.state or "", "offline")
        print(i, PROVIDERS[provider].name, found)
    choice = int(prompt("Provider number: "))
    if not 1 <= choice <= len(ids):
        raise ValueError
    provider = ids[choice - 1]
    updates = {}
    key = server_key(settings, provider) or keys.get(provider, "")
    if provider == "ollama":
        if (
            local.state == "empty"
            and local.suggested
            and yes(f"Download {local.suggested} (4 GB)?")
        ):
            async for event in catalog.download():
                if "error" in event:
                    print(
                        "Update Ollama at https://ollama.com/download"
                        if event["error"] == "upgrade"
                        else "Download failed."
                    )
                    return NOT_RUN
                print(event.get("completed", 0), "of", event.get("total", 0), "bytes", end="\r")
            print("Download finished.")
        elif local.error:
            print("No local model available.", local.error)
    else:
        setting = PROVIDERS[provider].setting
        if provider == "own":
            address = prompt("Server address including /v1: ").strip()
            OwnAISettings(own_ai_url=address)
            updates["PEVOK_OWN_AI_URL"] = address
            if address != settings.own_ai_url:
                key = ""
                updates["PEVOK_OWN_AI_KEY"] = ""
            settings.own_ai_url = address
            setting = "PEVOK_OWN_AI_KEY"
        if not key or yes("Replace the existing key?"):
            typed = prompt(
                "API key (optional): " if provider == "own" else "API key: ", secret=True
            ).strip()
            if not typed and provider != "own":
                raise ValueError
            if setting:
                updates[setting] = typed
            key = typed
        if provider == "own":
            settings.own_ai_key = SecretStr(key)
    listed = await catalog.discover(provider, key, own_ai(settings))
    for i, name in enumerate(listed.models, 1):
        print(i, name)
    if not listed.models:
        print("No list available. Type the model name.")
    name = prompt("Model number or name: ").strip()
    if name.isdecimal() and 1 <= int(name) <= len(listed.models):
        name = listed.models[int(name) - 1]
    model = provider + ":" + name
    change = Choices(model=model)
    ai = ChosenAI(sessions, settings)
    if cloud_elsewhere(model):
        print("Use a local Ollama model on that server.")
        return NOT_RUN
    if yes("Test with a made-up answer? One provider call may cost money. Local tests run twice."):
        while True:
            result = await ai.check(model, key)
            if result.ok:
                print("It works.", result.seconds, "seconds.")
                if result.warm_seconds is not None:
                    print("Repeat:", result.warm_seconds, "seconds.", result.speed)
                break
            print(
                {
                    "key": "Check your key.",
                    "money": "Check your credit.",
                    "busy": "Provider busy.",
                    "model": "Check the model name.",
                    "format": "Unexpected reply.",
                    "unreachable": "Cannot reach the provider.",
                }.get(result.trouble or "", "The test failed.")
            )
            if not yes("Try again?"):
                if not yes("Save anyway?"):
                    return NOT_RUN
                break
    async with sessions.begin() as db:
        if (await choices(db, settings)).model != current.model:
            print("Another person changed the main AI. Nothing saved.")
            return NOT_RUN
        await choose(db, change, "command line")
        if updates:
            write_settings(path, updates)
    print("Saved. Restart Pevok and any workers." if updates else "Saved. Nothing else to do.")
    return 0


async def run_connect(settings: Settings) -> int:
    engine = make_engine(settings.database_url)
    try:
        path = Path(os.getenv("PEVOK_CONNECT_FILE", ".env"))
        return await connect(settings, async_sessionmaker(engine, expire_on_commit=False), path)
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(prog="pevok")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="start the web server")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8700)
    commands.add_parser("connect", help="set up the main AI")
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
    if args.command == "connect" and not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("Open a terminal to connect an AI.")
        return NOT_RUN
    load_dotenv(".env")  # The AI libraries read their keys from the environment, not from Settings.

    if os.getenv("PEVOK_DOCKER") == "1":
        os.environ.setdefault("OLLAMA_HOST", "http://host.docker.internal:11434")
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
    if args.command == "connect":
        try:
            return asyncio.run(run_connect(settings))
        except (KeyboardInterrupt, EOFError):
            print("Setup cancelled.")
        except LimitReached:
            print("Monthly AI limit reached.")
        except Exception:
            print("Setup failed. Check the settings and database connection.")
        return NOT_RUN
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
