from alembic import command
from alembic.config import Config

from tests.integration.conftest import ROOT


def test_migrations_match_the_tables(database_url: str) -> None:
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["url"] = database_url
    command.check(config)
