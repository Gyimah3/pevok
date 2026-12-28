import argparse
import asyncio
from datetime import timedelta

import uvicorn
from sqlalchemy.ext.asyncio import async_sessionmaker

from pevok.api.app import create_app
from pevok.core.config import Settings
from pevok.db.engine import make_engine
from pevok.interviews.access import new_interview

MAX_MESSAGE_BYTES = 256 * 1024


async def _new_interview(settings: Settings, hours: float) -> None:
    engine = make_engine(settings.database_url)
    async with async_sessionmaker(engine).begin() as db:
        interview_id, key = await new_interview(db, timedelta(hours=hours))
    await engine.dispose()
    print(f"interview {interview_id}\nkey       {key}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="pevok")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="start the web server")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8700)
    new = commands.add_parser("new-interview", help="make an empty interview to develop with")
    new.add_argument("--hours", type=float, default=24)
    args = parser.parse_args()

    settings = Settings()  # type: ignore[call-arg]  # Read from the environment.
    if args.command == "serve":
        uvicorn.run(
            create_app(settings), host=args.host, port=args.port, ws_max_size=MAX_MESSAGE_BYTES
        )
    else:
        asyncio.run(_new_interview(settings, args.hours))
