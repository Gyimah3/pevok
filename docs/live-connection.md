# The live connection

Connect to `/live`. Every message is JSON.

**1. The browser says who it is**, within 10 seconds. The key is never put in the address, because addresses end up in logs.

```json
{"type": "hello", "key": "...", "after": 0}
```

`after` is the last event number the browser already has. After a dropped connection, send that number and only the missed events come back.

**2. The server answers, then sends events in order.**

```json
{"type": "ready", "after": 0}
{"type": "event", "seq": 1, "kind": "answer", "data": {}, "at": "2026-12-28T12:00:00+00:00"}
```

Event numbers can skip: some events are only for the employer.

**3. The browser sends an answer** with its own new `message_id`.

```json
{"type": "answer", "message_id": "...", "question_id": "...", "text": "..."}
{"type": "saved", "message_id": "...", "seq": 2}
```

Until `saved` arrives, keep the answer and send it again with the **same** `message_id` after reconnecting.

## When something is wrong

| Error code | Meaning |
|---|---|
| `bad_message` | The message was not understood. Nothing was saved. |
| `message_id_reused` | That id was already used for different words. |
| `interview_closed` | The interview is over. |

| Close code | Meaning | Reconnect? |
|---|---|---|
| `4401` | Wrong or expired key | No |
| `4408` | No valid hello in time | Yes |
| `1009` | Message too large | No |
| `1011` | Server problem | Yes, waiting longer each time |

A page on a website that is not in `PEVOK_ALLOWED_ORIGINS` is refused before it connects.
