"""Accounts for candidates and employers: a password, then an authenticator app, then backup codes.

Every refusal is raised after the transaction ends, so a wrong guess is always counted.
"""

import asyncio
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Literal, NamedTuple

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.accounts import authenticator, passwords
from pevok.core.keys import fingerprint, new_key
from pevok.db.engine import Sessions
from pevok.db.tables import Account, BackupCode, Change, EmployerInvite, Session

Side = Literal["candidate", "employer"]
SESSION = "pevok_session"
"""The name of the cookie that holds a candidate's session token."""
EMPLOYER_SESSION = "pevok_employer"
SETUP_LINK_FOR = timedelta(hours=24)
HOST = "command line"
"""Whoever runs Pevok's commands, in the change log."""
SIGNED_IN_FOR = timedelta(hours=24)
FREE_GUESSES = 5
FIRST_LOCK = timedelta(seconds=30)
LONGEST_LOCK = timedelta(minutes=15)
HASHES_AT_ONCE = 4

Stage = Literal["none", "authenticator", "codes", "ready"]
"""What the person still has to do. `none` means there is no account."""


class Refused(Exception):
    def __init__(self, code: str, wait: int = 0) -> None:
        super().__init__(code)
        self.code = code
        self.wait = wait
        """Seconds until another try is allowed."""


class State(NamedTuple):
    stage: Stage
    signed_in: bool


class Setup(NamedTuple):
    key: str
    link: str
    picture: str


async def state(db: AsyncSession, side: Side, email: str, token: str | None) -> State:
    account = await db.scalar(select(Account).where(Account.side == side, Account.email == email))
    if account is None:
        return State("none", False)
    return State(_stage(account), await _has_session(db, account, token))


async def remove_account(db: AsyncSession, side: Side, email: str) -> bool:
    """Removes the sign-in only. Interviews and answers stay."""
    gone = await db.scalar(
        delete(Account).where(Account.side == side, Account.email == email).returning(Account.id)
    )
    if gone is not None:
        # A candidate's email must not stay in the log.
        about = email if side == "employer" else ""
        db.add(Change(by=HOST, action="sign_in_reset", about=about))
    return gone is not None


async def invite_employer(db: AsyncSession, email: str) -> str:
    """Returns the key of a link that creates one employer account. An older link stops working."""
    if (await state(db, "employer", email, None)).stage != "none":
        raise Refused("account_exists")
    key = new_key()
    made = {"key_fingerprint": fingerprint(key), "expires_at": datetime.now(UTC) + SETUP_LINK_FOR}
    await db.execute(
        insert(EmployerInvite)
        .values(email=email, **made)
        .on_conflict_do_update(index_elements=[EmployerInvite.email], set_=made)
    )
    db.add(Change(by=HOST, action="employer_invited", about=email))
    return key


async def invited_employer(db: AsyncSession, key: str) -> str | None:
    """The email this setup link is for, if it still works."""
    return await db.scalar(
        select(EmployerInvite.email).where(
            EmployerInvite.key_fingerprint == fingerprint(key),
            EmployerInvite.expires_at > datetime.now(UTC),
        )
    )


async def signed_in_as(db: AsyncSession, side: Side, token: str | None) -> tuple[str, Stage] | None:
    """The email and next step of whoever holds this session token."""
    if not token:
        return None
    account = await db.scalar(
        select(Account)
        .join(Session, Session.account_id == Account.id)
        .where(
            Account.side == side,
            Session.token_fingerprint == fingerprint(token),
            Session.expires_at > datetime.now(UTC),
        )
    )
    return (account.email, _stage(account)) if account else None


class Accounts:
    def __init__(self, sessions: Sessions, server_key: str, side: Side) -> None:
        self._sessions = sessions
        self._side = side
        self._key = server_key
        # Taken before a database connection, so a flood of guesses cannot use up either.
        self._hashing = asyncio.Semaphore(HASHES_AT_ONCE)

    async def create(self, email: str, password: str) -> str:
        """Returns the token of a new session."""
        if not passwords.is_strong(password, email):
            raise Refused("weak_password")
        async with self._hashing:
            hashed = await asyncio.to_thread(passwords.hash_password, password)
        async with self._sessions.begin() as db:
            account_id = await db.scalar(
                insert(Account)
                .values(
                    side=self._side,
                    email=email,
                    password_hash=hashed,
                    authenticator_salt=secrets.token_hex(16),
                )
                .on_conflict_do_nothing(index_elements=[Account.side, Account.email])
                .returning(Account.id)
            )
            if account_id is not None:
                if self._side == "employer":
                    await db.execute(delete(EmployerInvite).where(EmployerInvite.email == email))
                    db.add(Change(by=email, action="employer_joined", about=email))
                account = await db.get_one(Account, account_id)
                return self._new_session(db, account)
        raise Refused("account_exists")

    async def sign_in(self, email: str, password: str, code: str, backup_code: str) -> str:
        """Needs the password and, once the app is set up, one kind of code."""
        token = None
        async with self._hashing, self._sessions.begin() as db:
            account = await self._find_locked(db, email)
            if account is None:
                # Take as long as a wrong password, so nobody can test which emails exist.
                await asyncio.to_thread(passwords.hash_password, password)
                raise Refused("wrong_sign_in")
            wait = _wait(account)
            if not wait:
                right = await asyncio.to_thread(passwords.is_right, password, account.password_hash)
                if right and account.authenticator_at is not None:
                    if backup_code:
                        right = await self._use_backup_code(db, account, backup_code)
                    else:
                        right = self._use_code(account, code)
                _count(account, right)
                if right:
                    now = datetime.now(UTC)
                    await db.execute(
                        delete(Session).where(
                            Session.account_id == account.id, Session.expires_at <= now
                        )
                    )
                    token = self._new_session(db, account)
        if wait:
            raise Refused("locked", wait)
        if token is None:
            raise Refused("wrong_sign_in")
        return token

    async def sign_out(self, token: str) -> None:
        async with self._sessions.begin() as db:
            await db.execute(delete(Session).where(Session.token_fingerprint == fingerprint(token)))

    async def authenticator(self, email: str, token: str | None, company: str) -> Setup:
        async with self._at(email, token, "authenticator") as (_, account):
            secret = authenticator.secret_for(self._key, account.authenticator_salt)
        link = authenticator.link_for(secret, company, email)
        return Setup(authenticator.typed_key(secret), link, authenticator.picture_of(link))

    async def confirm_authenticator(self, email: str, token: str | None, code: str) -> list[str]:
        """Returns the backup codes. They cannot be read again later."""
        codes: list[str] = []
        async with self._at(email, token, "authenticator") as (db, account):
            wait = _wait(account)
            if not wait:
                right = self._use_code(account, code)
                _count(account, right)
                if right:
                    account.authenticator_at = datetime.now(UTC)
                    codes = await self._new_codes(db, account)
        if wait:
            raise Refused("locked", wait)
        if not codes:
            raise Refused("wrong_code")
        return codes

    async def new_codes(self, email: str, token: str | None) -> list[str]:
        """For someone who closed the page before saving them."""
        async with self._at(email, token, "codes") as (db, account):
            return await self._new_codes(db, account)

    async def codes_saved(self, email: str, token: str | None) -> None:
        async with self._at(email, token, "codes") as (_, account):
            account.codes_saved_at = datetime.now(UTC)

    @asynccontextmanager
    async def _at(
        self, email: str, token: str | None, stage: Stage
    ) -> AsyncIterator[tuple[AsyncSession, Account]]:
        """The signed-in account, locked, if it is at this step."""
        async with self._sessions.begin() as db:
            account = await self._locked(db, email)
            if not await _has_session(db, account, token):
                raise Refused("sign_in_first")
            if _stage(account) != stage:
                raise Refused("not_this_step")
            yield db, account

    async def _locked(self, db: AsyncSession, email: str) -> Account:
        account = await self._find_locked(db, email)
        if account is None:
            raise Refused("no_account")
        return account

    async def _find_locked(self, db: AsyncSession, email: str) -> Account | None:
        found = select(Account).where(Account.side == self._side, Account.email == email)
        return await db.scalar(found.with_for_update())

    def _new_session(self, db: AsyncSession, account: Account) -> str:
        token = new_key()
        db.add(
            Session(
                token_fingerprint=fingerprint(token),
                account_id=account.id,
                expires_at=datetime.now(UTC) + SIGNED_IN_FOR,
            )
        )
        return token

    def _use_code(self, account: Account, code: str) -> bool:
        secret = authenticator.secret_for(self._key, account.authenticator_salt)
        typed = "".join(code.split())
        now = datetime.now(UTC).timestamp()
        step = authenticator.matching_step(secret, typed, now, account.last_code_step)
        if step is None:
            return False
        account.last_code_step = step
        return True

    async def _use_backup_code(self, db: AsyncSession, account: Account, code: str) -> bool:
        typed = authenticator.backup_fingerprint(self._key, str(account.id), code)
        used = await db.scalar(
            delete(BackupCode)
            .where(BackupCode.account_id == account.id, BackupCode.fingerprint == typed)
            .returning(BackupCode.fingerprint)
        )
        return used is not None

    async def _new_codes(self, db: AsyncSession, account: Account) -> list[str]:
        await db.execute(delete(BackupCode).where(BackupCode.account_id == account.id))
        codes = [authenticator.new_backup_code() for _ in range(authenticator.BACKUP_CODES)]
        for code in codes:
            made = authenticator.backup_fingerprint(self._key, str(account.id), code)
            db.add(BackupCode(account_id=account.id, fingerprint=made))
        return codes


def _stage(account: Account) -> Stage:
    if account.authenticator_at is None:
        return "authenticator"
    return "codes" if account.codes_saved_at is None else "ready"


async def _has_session(db: AsyncSession, account: Account, token: str | None) -> bool:
    if not token:
        return False
    found = await db.scalar(
        select(Session.account_id).where(
            Session.token_fingerprint == fingerprint(token),
            Session.account_id == account.id,
            Session.expires_at > datetime.now(UTC),
        )
    )
    return found is not None


def _wait(account: Account) -> int:
    if account.locked_until is None:
        return 0
    left = (account.locked_until - datetime.now(UTC)).total_seconds()
    return int(left) + 1 if left > 0 else 0


def _count(account: Account, right: bool) -> None:
    if right:
        account.failures, account.locked_until = 0, None
        return
    account.failures += 1
    if account.failures >= FREE_GUESSES:
        # Twice as long after every further wrong guess.
        doubled = FIRST_LOCK * 2 ** min(account.failures - FREE_GUESSES, 10)
        account.locked_until = datetime.now(UTC) + min(doubled, LONGEST_LOCK)
