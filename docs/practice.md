# The practice side

For students, early careers, and anyone with an interview coming. It is off until you set `PEVOK_PRACTICE=true` and start Pevok again, because **anyone who can open the server can then make an account**.

When it is on, `/` asks whether you are hiring or practising, and practice opens at `/practice`.

## How it works

1. Answer one question first, or make an account with a name, an email and a password.
2. Write a job and start, or choose the level, the kinds of question and the time.
3. Answer in writing. After each answer, the page shows three things a good answer has, next to your own words.
4. Try again, save an answer, or go on. Everything stays under **Progress**.

| | Kind | Like the real one |
|---|---|---|
| Hints and pauses | yes | no |
| Tries for each question | as many as you like | one |
| When the time is up | the clock counts on | the practice ends |

**No AI reads the answers, so there are no marks.** The 25 questions are Pevok's own, in `src/pevok/practice/questions.json`. Ones not answered yet come first.

## The clock

The server keeps it. An open page checks in every 10 seconds. In kind mode, at most 30 seconds of a silence are counted, so closing a laptop does not use up the time. Like the real one, the clock goes on without you.

An answer sent up to 10 seconds after the end of a "real" practice still counts.

## Privacy

- Practice has its own tables. Employers have no page that shows it.
- Whoever runs the server could still open its database. The page says so.
- The first question, before an account, stays in that browser tab until there is one.
- People can download or delete everything themselves, and delete the account.

## Accounts

A phone app is optional and can be added under **Account Settings**. Press your name to open them. Pevok sends no email, so an address is never checked, and signing up shows whether an address already has an account.

After a lost password or phone, check who is asking. Then:

```sh
uv run pevok reset-sign-in --practice ama@example.com
```

This prints a new password and turns the phone app off. The answers stay.
