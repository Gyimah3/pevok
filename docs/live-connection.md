# The live connection

Connect to `/live`. Every message is JSON.

**1. The browser says who it is**, within 10 seconds. The key is never put in the address, because addresses end up in logs. The browser also sends the sign-in cookie by itself.

```json
{"type": "hello", "key": "...", "after": 0}
```

`after` is the last event number the browser already has. After a dropped connection, send that number and only the missed events come back.

**2. The server answers, then sends events in order.**

```json
{"type": "ready", "after": 0, "now": "2026-12-28T12:00:00+00:00", "turn": null, "left": null}
{"type": "event", "seq": 1, "kind": "question", "at": "...",
 "data": {"turn": 1, "number": 1, "question_id": "bug", "text": "...", "follow_up": false, "seconds": 240}}
```

Event numbers can skip: some events are only for the employer.

The kinds are `question`, `answer`, `time_up`, `passed` and `finished`. To show the time left, compare the question's `at` with the server's `now`, not with the clock on the candidate's device. If `ready` names a `turn`, its `left` seconds are right for that question, because they include time given back after a lost connection.

**3. The browser starts** when the candidate is ready and has agreed. Sending it again is harmless.

```json
{"type": "start"}
```

**4. The browser sends an answer** with its own new `message_id` and the `turn` of the question.

```json
{"type": "answer", "message_id": "...", "turn": 1, "text": "..."}
{"type": "saved", "message_id": "...", "seq": 2}
```

Until `saved` arrives, keep the answer and send it again with the **same** `message_id` after reconnecting.

**5. The candidate may leave a question, or stop.**

```json
{"type": "pass", "turn": 1}
{"type": "end"}
```

**6. The browser shows who watches.** The server says it at each change, with first names. A name may be empty.

```json
{"type": "watched", "by": ["Maya"]}
{"type": "typing", "turn": 1, "text": "Our search page took"}
```

While `by` is not empty, the browser sends what stands in the answer box, at most four times a second. When `by` is empty, or the line drops, it sends nothing. These words are passed on in memory. They are never saved, logged or given to an AI.

## Watching

An employer's page connects to `/watch` with its sign-in cookie and says which interview.

```json
{"type": "watch", "interview": "..."}
```

The server answers with a whole `view` at each change: the question, the time left, the answers, what the candidate has shown, hints and what happened. `typing` messages come between. `{"type": "here"}` comes every 4 seconds; after 10 seconds without a word, the line is dead. After a view with `finished`, it closes.

`POST /api/employer/interviews/{id}/hint` gives the AI a hint: `{"question": "...", "text": "..."}`, with the id of the question it was written for. `GET /api/employer/live` lists the interviews that are going on.

Typed words reach watchers on the same server process only. If you run several, a watcher on another one sees each answer once it is sent. The sign works across all of them.

## Before the live connection

These take the key in the header `Authorization: Bearer ...`. Each answers with what the welcome page shows.

| Request | What it does |
|---|---|
| `GET /api/candidate` | reads the title, length, what is checked, and the state |
| `POST /api/candidate/agree` | agrees to an AI interview; `{"extra_time": true}` gives half as much time again |
| `POST /api/candidate/account...` | see [candidate accounts](accounts.md) |
| `POST /api/candidate/person` | asks for a person instead |
| `POST /api/candidate/export` | gives a copy of the answers, once signed in and finished |
| `POST /api/candidate/delete` | deletes the interview for good, once signed in |

## When something is wrong

| Error code | Meaning |
|---|---|
| `agree_first` | The candidate has not agreed to an AI interview yet. |
| `bad_message` | The message was not understood. Nothing was saved. |
| `message_id_reused` | That id was already used for different words. |
| `not_this_question` | That question is no longer open. |
| `time_up` | The answer came more than 5 seconds after the time ran out. |
| `interview_closed` | The interview is over. |

| Close code | Meaning | Reconnect? |
|---|---|---|
| `4401` | Wrong or expired key | No |
| `4403` | Not signed in, or the account is not finished | After signing in |
| `4404` | `/watch` only: this interview is not going on | No |
| `4408` | No valid hello in time | Yes |
| `4409` | `/watch` only: the candidate was not told that someone may watch | No |
| `1009` | Message too large | No |
| `1011` | Server problem | Yes, waiting longer each time |

A page on another website that is not in `PEVOK_ALLOWED_ORIGINS` is refused before it connects.
