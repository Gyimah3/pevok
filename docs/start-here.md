# Set up Pevok, step by step

For people who have never done this before. You copy a few lines, and Pevok runs on your own computer.

**You do not need Python, or any code.** Everything Pevok needs comes in one box, and a free app called Docker opens that box.

You need:

- a Mac, Windows or Linux computer with at least 8 GB of memory, and about 5 GB of free space (10 GB with the free AI)
- your phone, for sign-in codes
- the internet, for the first setup

## Step 1: get Docker

Docker Desktop is free for personal use, schools and small companies. Governments, and companies with 250 people or more or $10 million a year or more, must pay Docker for it.

### Mac

1. Open the [Docker page for Mac](https://docs.docker.com/desktop/setup/install/mac-install/). Not sure which button? Click the Apple menu, then **About This Mac**. If it says "Apple M" and a number, choose **Apple silicon**. If it says "Intel", choose **Intel chip**.
2. Open the file you downloaded. Drag Docker into **Applications**.
3. Open **Docker** from Applications, and accept its terms if you agree.
4. Open **Terminal**: press Command and Space, type `Terminal`, and press Enter.

### Windows

1. Click **Start**, type `PowerShell`, right-click it, and choose **Run as administrator**.
2. Type `wsl --install` and press Enter. This adds Ubuntu, a small Linux window that Pevok needs.
3. Restart the computer. Open **Ubuntu** from the Start menu, and choose a name and password for it. The password stays invisible while you type. That is normal.
4. Install Docker from the [Docker page for Windows](https://docs.docker.com/desktop/setup/install/windows-install/). Open **Docker Desktop**, and accept its terms if you agree.
5. In Docker Desktop, open **Settings → Resources → WSL Integration**, and check that Ubuntu is on.
6. Go back to the **Ubuntu** window. Type everything below there, not in PowerShell.

### Linux

Install [Docker Desktop for Linux](https://docs.docker.com/desktop/setup/install/linux/), open it, then open your terminal.

## Step 2: get Pevok and start it

Docker must be open. Copy these lines into the window from step 1, one at a time, and press Enter after each. Put your own email in the last one.

```sh
cd ~
curl -L https://github.com/Gyimah3/pevok/archive/refs/heads/main.tar.gz | tar xz
cd pevok-main
sh install/start.sh you@example.com
```

The last line takes a few minutes the first time, and shows a lot of text. It is ready when you see this:

```text
Pevok is running: http://127.0.0.1:8700/hire
Open this private link within 24 hours. It works once.
```

## Step 3: make your account

1. Copy the long link under those words into your browser. Keep it to yourself.
2. Choose a password with at least 12 characters.
3. Get **Google Authenticator** or **Microsoft Authenticator** on your phone. Both are free. Scan the square code, then type the 6 numbers it shows.
4. Save the backup codes somewhere safe. They let you in if you lose your phone.
5. Add your name and your company's name.

<img src="pictures/create-your-account.png" alt="The page that creates your account, with your email and a box for a password" width="560">

## Step 4: connect an AI

Pevok works without an AI, but then it only asks your own questions, and the follow-ups you write yourself. Choose one:

**Free, on your own computer**

1. Install [Ollama](https://ollama.com/download) and open it. On Windows, install the normal Windows version.
2. In Pevok, open **Company Settings → AI → Add Model**, and choose **Ollama**.
3. Press **Download** if the list is empty. It is about 4 GB.
4. Press **Test Model**, then **Save**. If the test says it is too slow, use an AI company instead.

On Linux, Ollama may first need to accept connections from Docker. See [connecting an AI](ai.md).

**With an AI company**

You need a key from OpenAI, Anthropic, Google or OpenRouter. They charge you for what you use. Choose the company under **Add Model** and paste the key there. Never send your key to anyone.

## Step 5: try your first interview

1. Press **New Interview**, and write the questions or let the AI help.
2. Press **Invite Candidate**, with your own name and email. Pevok sends no emails yet, so copy the link it shows.
3. Open the link in a private browser window, and answer as the candidate.

The link only opens on your own computer for now. To invite other people, follow [share it with ngrok](install.md#share-it-with-ngrok).

## Every day

- **Open it:** open Docker Desktop, wait a little, then go to http://127.0.0.1:8700/hire.
- **Stop it:** quit Docker Desktop. Your data stays.
- **Get a newer version:** [make a backup](install.md#back-up-stop-remove), then do step 2 again without your email. Your data and passwords stay.
- **Keep safe:** the file `install/.env` in the `pevok-main` folder. Without it, nobody can sign in.

## If something goes wrong

| You see | Do this |
|---|---|
| `Install Docker first` | Do step 1. On Windows, check **WSL Integration** too. |
| `Docker is not running` | Open Docker Desktop, wait until it is running, and try again. |
| `address already in use` or `port is already allocated` | Another app uses 8700. Open `install/.env`, change `PEVOK_PORT=8700` to `PEVOK_PORT=8701`, and run the last line of step 2 again. |
| The link has expired | Run the last line of step 2 again. It makes a new link. |
| Pevok can't reach Ollama | Open Ollama, then check again. |
| You lost your phone and your backup codes | In the `pevok-main/install` folder, run `docker compose exec app pevok reset-sign-in --employer you@example.com`. Then run the last line of step 2 again for a new link. |
| Something else | [Tell us what you see](https://github.com/Gyimah3/pevok/issues). Leave out passwords, links and candidates' names. |

We tried these steps on a Mac. The Windows and Linux steps follow Docker's and Microsoft's own guides, and we have not tried them ourselves yet. If one is wrong, please tell us.
