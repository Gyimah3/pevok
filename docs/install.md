# Installing and sharing

Never used a terminal? Follow [the step by step guide](start-here.md) instead.

You need [Docker](https://docs.docker.com/get-started/get-docker/). On Windows, run this inside WSL.

```sh
./install/start.sh you@example.com
```

This builds Pevok, starts it with its database, and prints the link that creates your employer account. Pevok then runs on http://127.0.0.1:8700/hire, and only this computer can open it.

Run `./install/start.sh` again after changing a setting or updating the code. It keeps your data and passwords.

## Settings

The first run makes `install/.env`. Keep a safe copy: without its secret key, nobody can sign in with their authenticator app.

| Setting | What it does |
|---|---|
| `PEVOK_PORT` | where Pevok opens on this computer |
| `PEVOK_KEEP_DAYS` | deletes each new candidate this many days after their interview |
| `PEVOK_PRACTICE` | `true` turns on the [practice side](practice.md) for anyone who can open the address |
| `PEVOK_PUBLIC_URL` | the address in the links you send |
| `NGROK_AUTHTOKEN` | turns on sharing |

For follow-up questions, open **Company Settings → AI → Add Model** over HTTPS or on localhost. Alternatively run `./install/connect.sh` and follow its restart instructions. Candidates see who may receive their answers before agreeing. See [Connecting an AI](ai.md).

You can also use Ollama or your own AI server. On the computer that runs Docker, they are not at `127.0.0.1`. See [connecting an AI](ai.md).

What you choose in Company Settings wins over `PEVOK_KEEP_DAYS` and `PEVOK_MODEL`.

## Share it with ngrok

Candidates elsewhere cannot open an address on your computer. [ngrok](https://ngrok.com) gives you one they can.

1. Make an ngrok account. Copy your token and your fixed address from its dashboard.
2. Put both in `install/.env` as `NGROK_AUTHTOKEN` and `PEVOK_PUBLIC_URL`.
3. Run `./install/start.sh`.

**Everything passes through ngrok.** ngrok opens the encryption on its servers before passing the traffic on, so passwords and answers go through a company you must trust. Pevok tells candidates this when your address has "ngrok" in it. If you use your own domain with ngrok, tell them yourself.

Pevok must stay running and your computer awake while people are interviewing. To stop sharing, empty `NGROK_AUTHTOKEN` and run the script again.

## Go back to an older version

A new version changes the database when it starts, and an older one cannot start with those changes. So let the new version undo them **before** you change the code. For the version before backup AIs, run this inside `install`:

```sh
docker compose exec -T db pg_dump -U pevok pevok > pevok-backup.sql   # just in case
docker compose stop app
docker compose run --rm app alembic downgrade ef0a94bcd30b
```

Then get the older code and run `./install/start.sh`. Do not run it earlier: the new version would make the changes again.

- The code after `downgrade` is the `revision` of the last migration the older version has. Its files are in `migrations/versions`.
- You lose the backup AI, the monthly limit and the count of tokens. A candidate who agreed to two AIs keeps only the first.
- If you use your own AI server, turn the AI off in Company Settings first. The older version does not know it.

## Back up, stop, remove

Run these inside `install`:

```sh
docker compose exec -T db pg_dump -U pevok pevok > pevok-backup.sql   # holds candidates' answers
docker compose --profile share down                                  # stop, and keep the data
docker compose --profile share down --volumes                        # delete everything for good
```
