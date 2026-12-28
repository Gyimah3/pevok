"""All settings, read from PEVOK_* variables or a .env file."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PEVOK_", env_file=".env", extra="ignore")

    database_url: str = Field(repr=False)
    allowed_origins: list[str] = ["http://localhost:3000"]
    """Websites whose pages may open a live connection."""
    model: str | None = None
    """The AI that suggests follow-up questions, as provider:model. None means no follow-ups."""
    worker_tasks: int = Field(default=8, ge=0)
    """How many saved jobs this server runs at once. 0 leaves them to `pevok worker`."""
    hello_seconds: float = Field(default=10, gt=0)
    """How long a new connection has to say who it is."""
    poll_seconds: float = Field(default=1, gt=0)
    """How often to look for events that another process saved."""
