# Standalone Telegram prototype

These scripts demonstrate the original keyword-based news alerts. They run
independently of the hosted MCAD review queue, database and AI monitor.
For the public map, reviewed incidents and subscriber commands, use the
[hosted service](hosting.md) and [operations guide](operations.md).

## Local setup

Use a fresh checkout with Python 3.12. Run the commands from the repository
root. The examples create a virtual environment and use its interpreter
directly, so activation is optional.

**macOS or Linux**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

For the remaining commands, replace `.venv/bin/python` with
`.\.venv\Scripts\python.exe` on Windows.

## Check the filter without contacting a provider

This example uses a fictional headline. The expected output is `['port of']`.

```sh
.venv/bin/python -c "from filters import matching_keywords; print(matching_keywords({'title': 'Cyberattack disrupts Port of Example'}))"
```

To inspect live news without sending Telegram messages, run any of the
following commands. Each reads a public BleepingComputer feed or archive page.

| Command | Output |
| --- | --- |
| `.venv/bin/python news.py` | Recent RSS article count and up to five headlines and links |
| `.venv/bin/python filters.py` | A synthetic example followed by maritime keywords matched in recent titles and summaries |
| `.venv/bin/python archive.py` | Up to five security reports with incident-related words in their titles, in port archive display order |

A keyword match is a lead for human review. Articles may repeat the same story,
describe old events or have no connection to a maritime cybersecurity incident.

## Optional Telegram test

Use a dedicated test bot and a private chat you control. Keep the token private.
Start the bot conversation in Telegram before testing delivery. In the repository
root, create a local `.env` file from [the example](../.env.example) if needed.
Set the following values using your test credentials.

```dotenv
TELEGRAM_BOT_TOKEN=<your test bot token>
TELEGRAM_CHAT_ID=<numeric destination chat ID for automatic alerts>
```

The command listener only needs the token. Automatic alerts also need a chat ID.
Check for previously exported variables, which take precedence over `.env`.
The standalone scripts contact external services directly, even when the hosted
application's background workers are disabled.

| Command | Behavior |
| --- | --- |
| `.venv/bin/python commands.py` | Listens for private messages. `/start` and `/help` explain the commands. `/latest` replies with the first matching report in the port archive. |
| `.venv/bin/python bot.py` | Immediately checks the RSS feed and sends matching article links to the configured chat. It waits 15 minutes between checks. |

Run one listener per bot token. A second listener, including the hosted
Telegram worker, competes for incoming updates. To exercise both standalone
modes, run one instance of each script in separate terminals. Press **Ctrl+C**
in each terminal to stop it.

## Troubleshooting

- **No reply.** Confirm the command listener is running, the conversation is
  private and the test token belongs to that bot. An empty or unavailable
  archive can leave `/latest` without a matching report.
- **No alerts.** Check the configured destination and the RSS output. The
  sender skips links already recorded in `sent_links.json`. This file belongs
  to the checkout and is shared across destinations using that checkout.
- **History error.** Stop the sender and inspect the local history file. It must
  be a JSON array of link strings. Restore a valid copy if available. Removing
  the file can cause repeat alerts, as can an interruption after Telegram
  accepts a message but before the sender saves the link.

Keep `.env` and delivery history out of Git. If a token is exposed, revoke it
through BotFather and replace it in the affected test environment.
