"""What signing in looks like on both sides."""

from typing import Literal

from fastapi import HTTPException, Response
from pydantic import BaseModel, Field

from pevok.accounts.accounts import SIGNED_IN_FOR, Refused
from pevok.core.config import Settings

STATUS = {"wrong_sign_in": 403, "wrong_code": 403, "sign_in_first": 403, "locked": 429}
"""Every other refusal is a 409: right person, wrong moment."""


class NewAccount(BaseModel):
    password: str = Field(max_length=1000, repr=False)


class SignIn(NewAccount):
    code: str = Field(default="", max_length=20, repr=False)
    backup_code: str = Field(default="", max_length=40, repr=False)


class NewPassword(SignIn):
    new_password: str = Field(max_length=1000, repr=False)


class Code(BaseModel):
    code: str = Field(max_length=20, repr=False)


class Authenticator(BaseModel):
    key: str
    link: str
    picture: str


class BackupCodes(BaseModel):
    codes: list[str]


def refusal(refused: Refused) -> HTTPException:
    headers = {"Retry-After": str(refused.wait)} if refused.wait else None
    return HTTPException(STATUS.get(refused.code, 409), refused.code, headers)


BROWSERS = ("Edg", "Edge"), ("OPR", "Opera"), ("Firefox", "Firefox"), ("Chrome", "Chrome")
SYSTEMS = (
    ("iPhone", "iPhone"),
    ("iPad", "iPad"),
    ("Android", "Android"),
    ("Mac OS", "Mac"),
    ("Windows", "Windows"),
    ("Linux", "Linux"),
)


def device_name(agent: str | None) -> str:
    """A few plain words, such as "Chrome on Mac". The full text is never kept."""

    def first(known: tuple[tuple[str, str], ...]) -> str | None:
        return next((name for sign, name in known if sign in (agent or "")), None)

    # Every Chrome also calls itself Safari, so Safari comes last.
    browser, system = first((*BROWSERS, ("Safari", "Safari"))), first(SYSTEMS)
    if browser is None:
        return "Unknown browser"
    return f"{browser} on {system}" if system else browser


class SignInCookie:
    """Pages cannot read it, and browsers do not send it from other websites."""

    def __init__(self, name: str, settings: Settings) -> None:
        self._name = name
        self._secure = settings.public_url.startswith("https://")

    def set(self, response: Response, token: str) -> None:
        response.set_cookie(
            self._name,
            token,
            max_age=int(SIGNED_IN_FOR.total_seconds()),
            httponly=True,
            samesite=self._same_site,
            secure=self._secure,
        )

    def remove(self, response: Response) -> None:
        response.delete_cookie(
            self._name, httponly=True, samesite=self._same_site, secure=self._secure
        )

    _same_site: Literal["strict"] = "strict"
