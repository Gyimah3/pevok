# Accounts

Candidates, employers and people who practise have separate accounts, even with the same email. See [employers](employers.md) and [practice](practice.md).

## Candidates

A candidate needs three things before an interview starts: a password, an authenticator app, and saved backup codes. One account serves every interview for the same email.

The private link says **which interview**. Signing in says **it is the right person**. Every request needs the link's key, so another website cannot use the sign-in cookie alone.

**The first person to open a link creates the account.** So send the link only to the candidate's own email.

## The steps

| Step | Request under `/api/candidate/account` |
|---|---|
| Create the account | `POST /` with `password`, after agreeing to the AI interview |
| See the square code and key | `GET /authenticator` |
| Confirm the first code, and get 8 backup codes | `POST /authenticator` with `code` |
| Make new codes, if the page was closed too early | `POST /codes` |
| Say they are saved | `POST /codes/saved` |
| Come back later | `POST /sign-in` with `password` and `code` or `backup_code` |
| Leave | `POST /sign-out` |

A refusal has a short reason in `detail`, such as `weak_password`, `wrong_sign_in` or `locked`.

## What is stored

| Thing | How |
|---|---|
| Password | a slow scrypt hash (64 MB for each guess) |
| Authenticator secret | not stored; made from `PEVOK_SECRET_KEY` and a random value each time |
| Backup codes | keyed fingerprints; each is deleted when used |
| Sign-in | a fingerprint of the cookie; it ends after 24 hours |

**Keep `PEVOK_SECRET_KEY` safe, and apart from database backups.** If it is lost or changed, every candidate must be reset.

## Guessing

After 5 wrong tries the account waits 30 seconds, then twice as long after each further wrong try, up to 15 minutes. A 6-digit code works once.

## A lost phone or password

Check who is asking first. Then:

```sh
uv run pevok reset-sign-in sam@example.com
```

This removes only the sign-in. Interviews and answers stay, and the candidate signs up again from their link.
