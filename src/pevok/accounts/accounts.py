"""Accounts for all sides: a password, then an authenticator app, then backup codes.

People who only practise may leave out the app.

Every refusal is raised after the transaction ends, so a wrong guess is always counted.
"""

import asyncio
import secrets
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Literal, NamedTuple

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from pevok.accounts import authenticator, passwords
from pevok.core.keys import fingerprint, new_key
from pevok.db.engine import Sessions
from pevok.db.tables import Account, BackupCode, Change, EmployerInvite, Session

Side = Literal["candidate", "employer", "practice"]
SESSION = "pevok_session"
"""The name of the cookie that holds a candidate's session token."""
EMPLOYER_SESSION = "pevok_employer"
PRACTICE_SESSION = "pevok_practice"
SETUP_LINK_FOR = timedelta(hours=24)
HOST = "command line"
"""Whoever runs Pevok's commands, in the change log."""
SIGNED_IN_FOR = timedelta(hours=24)
FREE_GUESSES = 5
FIRST_LOCK = timedelta(seconds=30)
LONGEST_LOCK = timedelta(minutes=15)
HASHES_AT_ONCE = 4
MOST_DEVICES = 20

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


async def reset_practice(db: AsyncSession, email: str) -> str | None:
    """Gives someone who practises a new password and ends their phone app and sign-ins.

    Their account stays, because their answers belong to it.
    """
    account = await db.scalar(
        select(Account).where(Account.side == "practice", Account.email == email).with_for_update()
    )
    if account is None:
        return None
    password = new_key()
    account.password_hash = await asyncio.to_thread(passwords.hash_password, password)
    account.authenticator_at = account.codes_saved_at = account.next_salt = None
    account.failures, account.locked_until = 0, None
    await db.execute(delete(BackupCode).where(BackupCode.account_id == account.id))
    await db.execute(delete(Session).where(Session.account_id == account.id))
    # An email of someone who practises must not stay in the log.
    db.add(Change(by=HOST, action="sign_in_reset", about=""))
    return password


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


async def account_of(db: AsyncSession, side: Side, token: str | None) -> Account | None:
    """The finished account that holds this session token."""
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
    return account if account and _stage(account) == "ready" else None


class Device(NamedTuple):
    device: str
    since: datetime
    here: bool


async def name_of(db: AsyncSession, side: Side, email: str) -> str:
    found = select(Account.name).where(Account.side == side, Account.email == email)
    return await db.scalar(found) or ""


async def rename(db: AsyncSession, side: Side, email: str, name: str) -> None:
    account = Account.side == side, Account.email == email
    await db.execute(update(Account).where(*account).values(name=name))


async def devices(db: AsyncSession, side: Side, email: str, token: str) -> list[Device]:
    """Every signed-in browser, newest first."""
    rows = await db.scalars(
        select(Session)
        .join(Account, Account.id == Session.account_id)
        .where(Account.side == side, Account.email == email, Session.expires_at > datetime.now(UTC))
        .order_by(Session.created_at.desc())
        .limit(MOST_DEVICES)
    )
    here = fingerprint(token)
    return [Device(s.device, s.created_at, s.token_fingerprint == here) for s in rows]


async def codes_left(db: AsyncSession, side: Side, email: str) -> int:
    query = (
        select(func.count())
        .select_from(BackupCode)
        .join(Account, Account.id == BackupCode.account_id)
        .where(Account.side == side, Account.email == email)
    )
    return (await db.execute(query)).scalar_one()


class Proof(NamedTuple):
    """What someone types to show it is really them, even when they are signed in."""

    password: str
    code: str
    backup_code: str


class Accounts:
    def __init__(self, sessions: Sessions, server_key: str, side: Side) -> None:
        self._sessions = sessions
        self._side = side
        self._key = server_key
        # Taken before a database connection, so a flood of guesses cannot use up either.
        self._hashing = asyncio.Semaphore(HASHES_AT_ONCE)

    async def create(self, email: str, password: str, device: str = "", name: str = "") -> str:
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
                    name=name,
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
                return self._new_session(db, account, device)
        raise Refused("account_exists")

    async def sign_in(
        self, email: str, password: str, code: str, backup_code: str, device: str = ""
    ) -> str:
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
                right = await self._is_them(db, account, Proof(password, code, backup_code))
                if right:
                    now = datetime.now(UTC)
                    await db.execute(
                        delete(Session).where(
                            Session.account_id == account.id, Session.expires_at <= now
                        )
                    )
                    token = self._new_session(db, account, device)
        if wait:
            raise Refused("locked", wait)
        if token is None:
            raise Refused("wrong_sign_in")
        return token

    async def _is_them(self, db: AsyncSession, account: Account, proof: Proof) -> bool:
        """Counts a wrong guess, so ask only when the account is not locked."""
        right = await asyncio.to_thread(passwords.is_right, proof.password, account.password_hash)
        if right and account.authenticator_at is not None:
            if proof.backup_code:
                right = await self._use_backup_code(db, account, proof.backup_code)
            else:
                right = self._use_code(account, proof.code)
        _count(account, right)
        return right

    async def _proven[T](
        self,
        email: str,
        token: str | None,
        proof: Proof,
        change: Callable[[AsyncSession, Account], Awaitable[T]],
    ) -> T:
        """Makes one change to a finished account, after the person proves who they are."""
        done: list[T] = []
        async with self._hashing, self._at(email, token, "ready") as (db, account):
            wait = _wait(account)
            if not wait and await self._is_them(db, account, proof):
                done.append(await change(db, account))
        if wait:
            raise Refused("locked", wait)
        if not done:
            raise Refused("wrong_sign_in")
        return done[0]

    async def change_password(
        self, email: str, token: str | None, proof: Proof, password: str
    ) -> None:
        """Signs out every other browser too, in case someone else knew the old one."""
        if not passwords.is_strong(password, email):
            raise Refused("weak_password")

        async def change(db: AsyncSession, account: Account) -> None:
            account.password_hash = await asyncio.to_thread(passwords.hash_password, password)
            await _end_others(db, account, token)

        await self._proven(email, token, proof, change)

    async def replace_codes(self, email: str, token: str | None, proof: Proof) -> list[str]:
        """The old backup codes stop working."""
        return await self._proven(email, token, proof, self._new_codes)

    async def new_phone(self, email: str, token: str | None, proof: Proof, company: str) -> Setup:
        """The old app keeps working until the new one shows a right code."""

        async def change(_: AsyncSession, account: Account) -> str:
            account.next_salt = secrets.token_hex(16)
            return account.next_salt

        return self._setup(await self._proven(email, token, proof, change), company, email)

    async def confirm_phone(self, email: str, token: str | None, code: str) -> list[str]:
        """Returns new backup codes and signs out every other browser."""
        codes: list[str] = []
        async with self._at(email, token, "ready") as (db, account):
            if account.next_salt is None:
                raise Refused("not_this_step")
            wait = _wait(account)
            if not wait:
                secret = authenticator.secret_for(self._key, account.next_salt)
                step = _step(secret, code, 0)
                _count(account, step is not None)
                if step is not None:
                    account.authenticator_salt, account.next_salt = account.next_salt, None
                    account.last_code_step = step
                    if account.authenticator_at is None:  # Their first app, added later.
                        account.authenticator_at = account.codes_saved_at = datetime.now(UTC)
                    codes = await self._new_codes(db, account)
                    await _end_others(db, account, token)
        if wait:
            raise Refused("locked", wait)
        if not codes:
            raise Refused("wrong_code")
        return codes

    async def delete(self, email: str, token: str | None, proof: Proof) -> None:
        """Deletes the account and everything that belongs to it, for good."""

        async def change(db: AsyncSession, account: Account) -> None:
            await db.delete(account)

        await self._proven(email, token, proof, change)

    async def sign_out_others(self, email: str, token: str | None) -> None:
        async with self._at(email, token, "ready") as (db, account):
            await _end_others(db, account, token)

    async def sign_out(self, token: str) -> None:
        async with self._sessions.begin() as db:
            await db.execute(delete(Session).where(Session.token_fingerprint == fingerprint(token)))

    async def authenticator(self, email: str, token: str | None, company: str) -> Setup:
        async with self._at(email, token, "authenticator") as (_, account):
            salt = account.authenticator_salt
        return self._setup(salt, company, email)

    def _setup(self, salt: str, company: str, email: str) -> Setup:
        secret = authenticator.secret_for(self._key, salt)
        link = authenticator.link_for(secret, company, email)
        return Setup(authenticator.typed_key(secret), link, authenticator.picture_of(link))

    async def verify_code(self, email: str, token: str | None, code: str) -> None:
        """Consume a fresh code with the same lockout as sign-in."""
        async with self._at(email, token, "ready") as (_, account):
            wait = _wait(account)
            if not wait:
                right = account.authenticator_at is not None and self._use_code(account, code)
                _count(account, right)
        if wait:
            raise Refused("locked", wait)
        if not right:
            raise Refused("wrong_code")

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

    def _new_session(self, db: AsyncSession, account: Account, device: str) -> str:
        token = new_key()
        db.add(
            Session(
                token_fingerprint=fingerprint(token),
                account_id=account.id,
                device=device,
                expires_at=datetime.now(UTC) + SIGNED_IN_FOR,
            )
        )
        return token

    def _use_code(self, account: Account, code: str) -> bool:
        secret = authenticator.secret_for(self._key, account.authenticator_salt)
        step = _step(secret, code, account.last_code_step)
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


def _step(secret: bytes, code: str, last: int) -> int | None:
    now = datetime.now(UTC).timestamp()
    return authenticator.matching_step(secret, "".join(code.split()), now, last)


async def _end_others(db: AsyncSession, account: Account, token: str | None) -> None:
    here = fingerprint(token or "")
    others = Session.account_id == account.id, Session.token_fingerprint != here
    await db.execute(delete(Session).where(*others))


def _stage(account: Account) -> Stage:
    if account.authenticator_at is None:
        # Practice holds only a person's own words, so the app is their choice.
        return "ready" if account.side == "practice" else "authenticator"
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
