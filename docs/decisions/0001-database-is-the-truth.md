# 1. The database is the only source of truth

**Decision:** save every event in Postgres first, then let live connections read it from there. No Redis.

**Why:** if events are sent first and saved second, a crash can lose an answer the candidate was told is safe. One store is also simpler for people hosting this themselves.

**Cost:** an event saved by another process can arrive up to one second late, and each open connection asks the database about once a second. If that becomes too much, add Postgres `LISTEN/NOTIFY` in `realtime/wake.py`. Nothing else has to change.
