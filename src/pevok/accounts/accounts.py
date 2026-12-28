"""Candidate accounts: a password, then an authenticator app, then backup codes.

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
from pevok.db.tables import Account, BackupCode, Session

SESSION = "pevok_session"
"""The name of the cookie that holds a session token."""
SIGNED_IN_FOR = timedelta(hours=24)
FREE_GUESSES = 5
FIRST_LOCK = timedelta(seconds=30)
LONGEST_LOCK = timedelta(minutes=15)
HASHES_AT_ONCE = 4

Stage = Literal["none", "authenticator", "codes", "ready"]
"""What the candidate still has to do. `none` means there is no account."""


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


async def state(db: AsyncSession, email: str, token: str | None) -> State:
    account = await db.scalar(select(Account).where(Account.email == email))
    if account is None:
        return State("none", False)
    return State(_stage(account), await _has_session(db, account, token))


async def remove_account(db: AsyncSession, email: str) -> bool:
    """Removes the sign-in only. Interviews and answers stay."""
    gone = await db.scalar(delete(Account).where(Account.email == email).returning(Account.id))
    return gone is not None


class Accounts:
    def __init__(self, sessions: Sessions, server_key: str) -> None:
        self._sessions = sessions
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
                .values(email=email, password_hash=hashed, authenticator_salt=secrets.token_hex(16))
                .on_conflict_do_nothing(index_elements=[Account.email])
                .returning(Account.id)
            )
            if account_id is not None:
                account = await db.get_one(Account, account_id)
                return self._new_session(db, account)
        raise Refused("account_exists")

    async def sign_in(self, email: str, password: str, code: str, backup_code: str) -> str:
        """Needs the password and, once the app is set up, one kind of code."""
        token = None
        async with self._hashing, self._sessions.begin() as db:
            account = await self._locked(db, email)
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
        account = await db.scalar(select(Account).where(Account.email == email).with_for_update())
        if account is None:
            raise Refused("no_account")
        return account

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
