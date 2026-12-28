# 4. Our code runs the interview, not the AI

**Decision:** the order, the clock, the skipping and the number of follow-ups are plain rules in `interviews/conductor.py`. The AI only suggests the words of a follow-up. LangChain connects us to the AI companies. LangGraph is not used here.

**Why:** every candidate gets the same rules, each decision can be explained, and the interview goes on when the AI is down. Saved jobs already give us the crash recovery LangGraph would add.

**Cost:** the interview cannot improvise. If a later part needs an AI that takes many steps by itself, such as practice coaching, look at LangGraph again.
