"""All settings, read from PEVOK_* variables or a .env file."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PEVOK_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    database_url: str = Field(repr=False)
    secret_key: str = Field(min_length=32, repr=False)
    """Protects authenticator secrets and backup codes. Keep it out of database backups."""
    allowed_origins: list[str] = ["http://localhost:3000"]
    """Websites whose pages may open a live connection."""
    public_url: str = "http://127.0.0.1:8700"
    """The address candidates open, such as your ngrok address."""
    web_dir: Path = Path("web/dist")
    """The built pages. Without them only the API runs."""
    keep_days: int | None = Field(default=None, ge=1, le=3650)
    """Delete new interviews this many days after they end. None keeps them until someone does."""
    model: str | None = None
    """The AI that suggests follow-up questions, as provider:model. None means no follow-ups."""
    practice: bool = False
    """Lets anyone who can open this server make an account and practise."""
    worker_tasks: int = Field(default=8, ge=0)
    """How many saved jobs this server runs at once. 0 leaves them to `pevok worker`."""
    hello_seconds: float = Field(default=10, gt=0)
    """How long a new connection has to say who it is."""
    poll_seconds: float = Field(default=1, gt=0)
    """How often to look for events that another process saved."""
