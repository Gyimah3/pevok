# 5. One shape for every provider

**Decision:** LangChain opens chat models, in `providers/chat.py`. Speech has two small protocols of our own, `Ears` and `Voice`. A framework such as Pipecat is looked at again when the live call is built. Which AI is asked, when the backup takes over and when a failing one is left alone are our own code, in `providers/backup.py`, not each library's retries.

**Why:** LangChain already connects us to many AI companies. For speech, two short shapes are enough to test a provider today, with no new dependency. A retry inside a library cannot move to another company, and cannot know which companies a candidate agreed to. Our own rules are the same for every provider.

**Cost:** we keep the speech rules and the failure handling ourselves. The libraries' own retries are still on, inside the 20 seconds each of our requests gets, so a provider may see more requests than Pevok counts. A framework for the live call may want other shapes, and then speech plugs would need an adapter.
