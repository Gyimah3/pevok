# The live connection

Connect to `/live`. Every message is JSON.

**1. The browser says who it is**, within 10 seconds. The key is never put in the address, because addresses end up in logs.

```json
{"type": "hello", "key": "...", "after": 0}
```

`after` is the last event number the browser already has. After a dropped connection, send that number and only the missed events come back.

**2. The server answers, then sends events in order.**

```json
{"type": "ready", "after": 0, "now": "2026-12-28T12:00:00+00:00"}
{"type": "event", "seq": 1, "kind": "question", "at": "...",
 "data": {"turn": 1, "question_id": "bug", "text": "...", "follow_up": false, "seconds": 240}}
```

Event numbers can skip: some events are only for the employer.

The kinds are `question`, `answer`, `time_up` and `finished`. To show the time left, compare the question's `at` with the server's `now`, not with the clock on the candidate's device.

**3. The browser starts** when the candidate is ready. Sending it again is harmless.

```json
{"type": "start"}
```

**4. The browser sends an answer** with its own new `message_id` and the `turn` of the question.

```json
{"type": "answer", "message_id": "...", "turn": 1, "text": "..."}
{"type": "saved", "message_id": "...", "seq": 2}
```

Until `saved` arrives, keep the answer and send it again with the **same** `message_id` after reconnecting.

## When something is wrong

| Error code | Meaning |
|---|---|
| `bad_message` | The message was not understood. Nothing was saved. |
| `message_id_reused` | That id was already used for different words. |
| `not_this_question` | That question is no longer open. |
| `time_up` | The answer came more than 5 seconds after the time ran out. |
| `interview_closed` | The interview is over. |

| Close code | Meaning | Reconnect? |
|---|---|---|
| `4401` | Wrong or expired key | No |
| `4408` | No valid hello in time | Yes |
| `1009` | Message too large | No |
| `1011` | Server problem | Yes, waiting longer each time |

A page on a website that is not in `PEVOK_ALLOWED_ORIGINS` is refused before it connects.
