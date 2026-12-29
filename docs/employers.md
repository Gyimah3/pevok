# The employer's side

Open `/hire`. The person hosting Pevok makes the first account, and every other one:

```sh
uv run pevok add-employer alex@example.com
```

This prints a private link. It works once, for 24 hours. Making another link for the same email ends the first one. Nobody can create an employer account from the web without such a link.

Someone who lost their password or phone needs a reset and then a new link:

```sh
uv run pevok reset-sign-in --employer alex@example.com
uv run pevok add-employer alex@example.com
```

## Your company's name and logo

The first person to sign in is asked for both, and can do it later under **Company Settings, Name and Logo**. Candidates then see them on every page, with a small "Interviews by Pevok" below.

- The logo shows only on interviews with the same company name, so an agency can interview for others.
- The browser turns the picture into a small PNG before sending it. The server takes nothing else.
- Anyone who has a logo's address can open it. The address cannot be guessed.

## From questions to a decision

1. **Write the questions.** List what a good answer shows, one thing on each line. The AI checks them one by one, and can ask about one that is missing. Two things on one line count as one, so half an answer can pass. They are saved while typing. **Save and Close** goes back to the list. If two people edit at once, the second is told instead of overwriting the first.
   **Shown first in results** lists the things every result starts with, five at most. Pevok suggests the first thing of each question, must-ask questions first. Press **Change** to choose others. People already invited keep the choice from when you invited them.
   Everyone gets a follow-up on these when there is time, even after a good answer. The AI writes it from their words. Press **Follow-Ups** to keep one ready for each, in case the AI has no good one. Other questions get a follow-up only when something is missing. To have none at all, set **Follow-ups** to **None**.
2. **Invite someone.** Pevok makes a private link and shows it once. Send it yourself: Pevok does not send emails yet.
3. **Read the results.** They start with the things you chose. Press one to go to the full answer, where the evidence is purple. Everything else you asked for is inside each question. There is no score.
   - **Clear evidence**: the AI found words that show it. It can be wrong, so read them.
   - **Not enough evidence**: we asked, and found no words that show it. The person may still be able to do it.
   - **They did not know, so Pevok asked something easier**: their words answer that easier question. They are not proof of the first one.
   - **Not asked**: we never got to it. Do not count it against them.
   - **Still reading** and **Not checked**: the AI has not finished, or could not read the answer. Read it yourself.
4. **Decide.** Press **Move Forward** or **Turn Down**. The candidate sees the decision and your message on their link, after signing in, for at least 30 days. Changing a decision replaces what they see, and the record keeps both.

A candidate can ask for a person, or for a new link when theirs has ended. Both appear on **Candidates** and on the **Dashboard** until someone deals with them, and the number beside **Candidates** counts them. A new link ends the old one at once and keeps every answer.

## Watching live

**Live** shows the interviews that are going on, if the candidate was told that someone may watch. Each card shows the words as they are typed. Press one to see more and to send a hint.

- You see the question, the time left, and the words as the candidate types them. Nothing is recorded.
- The candidate is told before they agree, and sees "Maya is watching" while you do. That includes having their card on your screen. They see your first name, or the company's name if you gave none.
- **Shown** lists what the AI has found in their words. It can miss things, and it is not a score.
- **Hint** asks the AI to bring something up. It is checked for fairness first. The AI may leave it out when the time is short or the candidate already said it. Three hints is the most for one question.
- **Changes** lists who watched and who sent a hint.
- To turn watching off, use **Your team may watch live** while you write the interview. Candidates invited before this existed were not told, so they are not on this page and nobody can watch them.

## Settings

There are two kinds.

- **Account Settings** are only yours. Press your name to open them: name, light or dark, password, phone app, backup codes, and signing out other browsers. Changes to signing in ask for your password and a code again.
- **Company Settings** are at the bottom of the side bar, and count for everyone: the name and logo, which AI asks follow-ups, its backup and monthly limit, how new interviews start, and how long answers are kept. See [connecting an AI](ai.md).

## Copies, deleting and the change log

Press the three dots beside a candidate, in a list or on their page.

- **Download Copy** saves one candidate as a JSON file: the questions, the answers, the decision and the full record.
- Candidates cannot delete their answers. They are told to ask you, and in many countries you must then do it.
- **Delete Candidate** removes all of that at once. Their account goes too, unless they have another interview. It cannot be undone.
- Candidates can download their own copy once they finish. It leaves out who decided.
- With `PEVOK_KEEP_DAYS=30`, Pevok deletes each new candidate 30 days after they finish, or after their link ends if they never did. Candidates see this before they start. Changing the setting, here or under **Company Settings, Candidate Data**, does not change what earlier candidates were told.
- **Changes** lists who did what. It stays after a candidate is deleted, without their name.

Pevok cannot delete files someone downloaded, or your own database backups.

## How it is protected

- Employer and candidate accounts are separate, even for the same email. Neither opens the other side.
- Every request needs the `X-Pevok` header, which browsers do not let other websites send. So another website cannot use the sign-in cookie.
- An unknown email and a wrong password give the same reply and take about as long.
- Everyone with an employer account sees every candidate.
