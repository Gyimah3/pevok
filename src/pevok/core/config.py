"""All settings, read from PEVOK_* variables or a .env file."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PEVOK_", env_file=".env", extra="ignore")

    database_url: str = Field(repr=False)
    allowed_origins: list[str] = ["http://localhost:3000"]
    """Websites whose pages may open a live connection."""
    hello_seconds: float = Field(default=10, gt=0)
    """How long a new connection has to say who it is."""
    poll_seconds: float = Field(default=1, gt=0)
    """How often to look for events that another process saved."""
