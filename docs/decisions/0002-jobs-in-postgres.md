# 2. Slow work is a saved job

**Decision:** keep jobs in a Postgres table. A worker borrows a job for 60 seconds and keeps renewing. If the worker dies, another one takes over.

**Why:** the job is saved together with the answer that caused it, so neither can exist without the other.

**Cost:** a job can run more than once, so every handler must be safe to repeat.
