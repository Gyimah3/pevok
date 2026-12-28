"""The account steps that employers and people who practise have in common."""

from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from pevok.accounts import accounts as people
from pevok.accounts.accounts import Accounts, Side
from pevok.api.sign_in import (
    Authenticator,
    BackupCodes,
    Code,
    NewPassword,
    SignIn,
    SignInCookie,
    device_name,
    refusal,
)
from pevok.core.text import Storable
from pevok.db.engine import Sessions


async def our_page(x_pevok: Annotated[str | None, Header()] = None) -> None:
    """Browsers do not let another website send this header, so it cannot use the cookie."""
    if x_pevok is None:
        raise HTTPException(403, "wrong_page")


class EmailSignIn(SignIn):
    email: Storable = Field(max_length=300)


class NewName(BaseModel):
    name: Annotated[Storable, Field(max_length=100)]


class DeviceView(BaseModel):
    device: str
    since: datetime
    here: bool


class Security(BaseModel):
    phone: bool
    """Whether signing in needs an authenticator app."""
    codes_left: int
    devices: list[DeviceView]


@contextmanager
def account_step() -> Iterator[None]:
    try:
        yield
    except people.Refused as refused:
        raise refusal(refused) from None


def proof(given: SignIn) -> people.Proof:
    return people.Proof(given.password, given.code, given.backup_code)


def add_account_routes(
    routes: APIRouter,
    sessions: Sessions,
    accounts: Accounts,
    cookie: SignInCookie,
    side: Side,
    cookie_name: str,
    view: Callable[[str | None], Awaitable[Any]],
    view_model: type[BaseModel],
) -> None:
    """`view` describes whoever holds a session token, as this side's pages want it."""

    def token_of(request: Request) -> str | None:
        return request.cookies.get(cookie_name)

    async def email_of(token: str | None, finished: bool = False) -> str:
        async with sessions() as db:
            found = await people.signed_in_as(db, side, token)
        if found is None or (finished and found[1] != "ready"):
            raise refusal(people.Refused("sign_in_first"))
        return found[0]

    @routes.post("/account/sign-in", response_model=view_model)
    async def sign_in(given: EmailSignIn, request: Request, response: Response) -> Any:
        with account_step():
            token = await accounts.sign_in(
                given.email.strip().lower(),
                given.password,
                given.code,
                given.backup_code,
                device_name(request.headers.get("User-Agent")),
            )
        cookie.set(response, token)
        return await view(token)

    @routes.post("/account/sign-out", response_model=view_model)
    async def sign_out(request: Request, response: Response) -> Any:
        if token := token_of(request):
            await accounts.sign_out(token)
        cookie.remove(response)
        return await view(None)

    @routes.get("/account/authenticator")
    async def show_authenticator(request: Request) -> Authenticator:
        token = token_of(request)
        email = await email_of(token)
        with account_step():
            setup = await accounts.authenticator(email, token, "Pevok")
        return Authenticator(key=setup.key, link=setup.link, picture=setup.picture)

    @routes.post("/account/authenticator")
    async def confirm(given: Code, request: Request) -> BackupCodes:
        token = token_of(request)
        email = await email_of(token)
        with account_step():
            codes = await accounts.confirm_authenticator(email, token, given.code)
        return BackupCodes(codes=codes)

    @routes.post("/account/codes")
    async def new_codes(request: Request) -> BackupCodes:
        token = token_of(request)
        email = await email_of(token)
        with account_step():
            return BackupCodes(codes=await accounts.new_codes(email, token))

    @routes.post("/account/codes/saved", response_model=view_model)
    async def codes_saved(request: Request) -> Any:
        token = token_of(request)
        email = await email_of(token)
        with account_step():
            await accounts.codes_saved(email, token)
        return await view(token)

    # Changing a finished account

    @routes.put("/account/name", response_model=view_model)
    async def rename(given: NewName, request: Request) -> Any:
        token = token_of(request)
        email = await email_of(token, finished=True)
        async with sessions.begin() as db:
            await people.rename(db, side, email, given.name.strip())
        return await view(token)

    @routes.get("/account/security")
    async def security(request: Request) -> Security:
        token = token_of(request)
        email = await email_of(token, finished=True)
        async with sessions() as db:
            account = await people.account_of(db, side, token)
            left = await people.codes_left(db, side, email)
            found = await people.devices(db, side, email, token or "")
        return Security(
            phone=account is not None and account.authenticator_at is not None,
            codes_left=left,
            devices=[DeviceView(device=d.device, since=d.since, here=d.here) for d in found],
        )

    @routes.post("/account/password")
    async def change_password(given: NewPassword, request: Request) -> None:
        token = token_of(request)
        email = await email_of(token, finished=True)
        with account_step():
            await accounts.change_password(email, token, proof(given), given.new_password)

    @routes.post("/account/codes/new")
    async def replace_codes(given: SignIn, request: Request) -> BackupCodes:
        token = token_of(request)
        email = await email_of(token, finished=True)
        with account_step():
            return BackupCodes(codes=await accounts.replace_codes(email, token, proof(given)))

    @routes.post("/account/phone")
    async def new_phone(given: SignIn, request: Request) -> Authenticator:
        token = token_of(request)
        email = await email_of(token, finished=True)
        with account_step():
            setup = await accounts.new_phone(email, token, proof(given), "Pevok")
        return Authenticator(key=setup.key, link=setup.link, picture=setup.picture)

    @routes.post("/account/phone/confirm")
    async def confirm_phone(given: Code, request: Request) -> BackupCodes:
        token = token_of(request)
        email = await email_of(token, finished=True)
        with account_step():
            return BackupCodes(codes=await accounts.confirm_phone(email, token, given.code))

    @routes.post("/account/sign-out-others")
    async def sign_out_others(request: Request) -> None:
        token = token_of(request)
        email = await email_of(token, finished=True)
        with account_step():
            await accounts.sign_out_others(email, token)
