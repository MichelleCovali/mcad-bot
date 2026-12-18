# Legacy standalone Telegram/RSS prototype

> Historical reference only. These instructions describe the original `bot.py`,
> `commands.py`, `archive.py` and `setup_telegram.py` scripts, not the integrated
> MCAD web application. Use the [current README](../README.md), [local setup](local-testing.md)
> and [hosting guide](hosting.md) for normal development and deployment.
>
> Legacy scripts send keyword-matched links directly and bypass the current
> candidate review and database-backed delivery workflow. If reproducing the
> prototype for historical testing, use a dedicated test bot and test chat in a
> separate local copy of the repository. Never run these scripts against the
> hosted MCAD bot, and do not share production credentials. All commands below
> are run from the repository root, not the `docs` folder.

## Before starting

You need:

- A computer with an internet connection.
- Telegram and a Telegram account.
- A dedicated test bot created through BotFather, with its token stored privately.
- A personal test chat ID and a separate local copy of the program.

The original team experiment used one shared bot with separate personal chat IDs.
That is historical context, not a requirement for today's application.

Follow only the installation section for your operating system.
Run commands one at a time and wait for each to finish.

## 1A. Install tools on macOS

### Install Git

Open Terminal using Command + Space, type Terminal, and press Enter.

Run:

```bash
xcode-select --install
```

Follow the installation window and wait until it finishes.
If the tools are already installed, continue.

Check Git:

```bash
git --version
```

### Install Python

Open the official download page:

```bash
open https://www.python.org/downloads/macos/
```

Download a standard Python 3.13 macOS installer and complete
the installation.

Then run:

```bash
open "/Applications/Python 3.13/Install Certificates.command"
```

Wait for the certificate installation to finish.

Close and reopen Terminal, then check:

```bash
python3.13 --version
```

### Install VS Code

Open:

```bash
open https://code.visualstudio.com/
```

Download the Mac version, open the downloaded file, and move
Visual Studio Code to Applications.

### Install Telegram

Open:

```bash
open https://telegram.org/apps
```

Install Telegram, or use the Telegram app already on your phone.
Sign in to your account.

Continue to section 2.

## 1B. Install tools on Windows

Open PowerShell from the Start menu.

Check whether Windows Package Manager is available:

```powershell
winget --version
```

If winget is not recognised, install or update “App Installer”
from the Microsoft Store, then reopen PowerShell.

Install Git:

```powershell
winget install --id Git.Git --exact --source winget
```

Install Python:

```powershell
winget install --id Python.Python.3.13 --exact --source winget
```

Install VS Code:

```powershell
winget install --id Microsoft.VisualStudioCode --exact --source winget
```

Accept installation prompts when asked.

Close and reopen PowerShell so it recognises the installed tools.

Check:

```powershell
git --version
py -3.13 --version
```

For Telegram, open its official download page:

```powershell
Start-Process "https://telegram.org/apps"
```

Install Telegram, or use the app on your phone.
Sign in to your account.

Continue to section 2.

## 1C. Install tools on Ubuntu Linux

These commands are for Ubuntu. Other Linux distributions may
require different installation commands.

Open Terminal and run:

```bash
sudo apt update
```

```bash
sudo apt install -y git python3 python3-venv python3-pip snapd
```

Install VS Code:

```bash
sudo snap install code --classic
```

Check:

```bash
git --version
python3 --version
```

Use a currently supported Ubuntu release with Python 3.10 or newer.

Install Telegram from https://telegram.org/apps, or use the app
on your phone. Sign in to your account.

Continue to section 2.

## 2. Clone the project

In Terminal or PowerShell, run:

```bash
git clone https://github.com/MichelleCovali/mcad-bot.git
```

```bash
cd mcad-bot
```

This creates the project inside your current folder.

If you already cloned it, enter your existing mcad-bot folder
and update it instead:

```bash
git pull
```

If the repository is private, ask Mihaela for access and follow
GitHub's authentication prompts.

## 3. Open the project in VS Code

1. Open Visual Studio Code.
2. Choose File → Open Folder.
3. Select the mcad-bot folder.
4. Open Extensions in the left sidebar.
5. Install the Python extension published by Microsoft.
6. Choose Terminal → New Terminal.

The terminal should be inside mcad-bot.

Check the project files:

```bash
git ls-files
```

You should see files including:

- bot.py
- news.py
- filters.py
- setup_telegram.py
- requirements.txt
- .env.example
- .gitignore

If setup_telegram.py or .env.example is missing, ask Mihaela
to push those files before continuing.

## 4. Create the Python environment

### macOS

```bash
python3.13 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
python -m pip install --upgrade pip
```

```bash
python -m pip install -r requirements.txt
```

### Ubuntu Linux

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

```bash
python -m pip install --upgrade pip
```

```bash
python -m pip install -r requirements.txt
```

### Windows PowerShell

```powershell
py -3.13 -m venv .venv
```

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

On Windows, these commands use the environment directly.
You do not need to activate it or change PowerShell's execution policy.

### Select the Python interpreter

In VS Code:

1. Open the Command Palette:
   - Mac: Command + Shift + P
   - Windows or Linux: Control + Shift + P
2. Search for Python: Select Interpreter.
3. Select the interpreter inside .venv.

## 5. Create your private settings file

Do this only if you do not already have a .env file.

On macOS or Linux:

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

In VS Code, open .env and enter:

```text
TELEGRAM_BOT_TOKEN=paste_your_dedicated_test_bot_token_here
TELEGRAM_CHAT_ID=
```

Replace the token placeholder with the real token.
Leave TELEGRAM_CHAT_ID empty for now.

Save the file.

Never upload .env to GitHub. Never share screenshots containing
the token.

Check that Git ignores it:

```bash
git check-ignore .env
```

Expected output:

```text
.env
```

If nothing appears, stop and check that .gitignore includes:

```text
.venv/
.env
__pycache__/
sent_links.json
```

Do not put a real token in .env.example.

## 6. Open your test bot in Telegram

Open the username or link provided by BotFather for your dedicated test bot.

Press Start.

The bot will not reply automatically. That is expected.

## 7. Save your personal chat ID

Only run setup_telegram.py for your dedicated test bot.
Stop any competing command listeners or setup scripts using that bot token first.

On macOS or Linux:

```bash
python setup_telegram.py
```

On Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe setup_telegram.py
```

The script shows a unique code, for example:

```text
setup-a1b2c3d4
```

1. Send your exact code to your dedicated test bot in Telegram.
2. Return to the terminal.
3. Press Enter.

Expected result:

```text
Success! Your chat ID was saved in .env.
```

Your private .env now contains:

- Your test bot token.
- Your personal test chat ID.

You do not need to enter the chat ID manually.

## 8. Send a test message

On macOS or Linux:

```bash
python -c "from bot import send_message; print('Sent:', send_message('MCAD connection test'))"
```

On Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -c "from bot import send_message; print('Sent:', send_message('MCAD connection test'))"
```

Expected output:

```text
Sent: True
```

Check Telegram. You should receive:

```text
MCAD connection test
```

This confirms your token and chat ID work.

## 9. Test the news feed

On macOS or Linux:

```bash
python news.py
```

On Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe news.py
```

You should see the number of articles found and up to five
article titles and links.

## 10. Test the maritime filter

On macOS or Linux:

```bash
python filters.py
```

On Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe filters.py
```

The filter displays matching articles, if any.

Zero real matches is normal when the recent feed contains
no matching maritime reports.

The fictional example in this script is only a local filter test.
It does not send anything to Telegram.

## 11. Choose how to run the bot

There are two separate programs. Choose the mode you want to use.

### Option A — Automatic alerts

Checks the recent RSS feed immediately, then every 15 minutes.
Sends matching links to the chat ID saved in your .env.

On macOS or Linux, with the virtual environment activated:

```bash
python bot.py
```

On Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe bot.py
```

Previously sent URLs are skipped using local history.

No Telegram message is expected when there are no new matches.

### Option B — Reply to Telegram commands

Listens for messages sent to your dedicated test bot.

On macOS or Linux, with the virtual environment activated:

```bash
python commands.py
```

On Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe commands.py
```

Keep the program running, then open your dedicated test bot in Telegram.

Send:

```text
/latest
```

The bot replies in the private chat that sent the command.

To see the available instructions, send:

```text
/help
```

### What /latest means

The command downloads BleepingComputer’s Port news archive:

https://www.bleepingcomputer.com/tag/port/

It finds security article headings containing incident-related
words such as cyberattack, ransomware, or breach.

It returns the first matching report in the archive’s display order.

It does not currently:

- Compare publication dates itself.
- Search the entire website.
- Search every maritime organisation or incident.
- Distinguish a newly reported incident from an update to an old one.

The result may be days, months, or years old.
It is the newest matching report listed in that archive,
not necessarily the latest maritime incident worldwide.

Repeated /latest commands may return the same link.
Command replies do not use the automatic alert sending history.

### Test bot coordination

Only one command listener should run for a given test bot token.

Do not run setup_telegram.py while commands.py is running.
Stop the command listener first, complete setup, and then restart it.
Never run either script against the hosted MCAD bot.

bot.py sends alerts but does not listen for commands.
commands.py listens for commands but does not run the scheduled
RSS checks.

To run both modes, use two terminals on the host computer:

- Run bot.py in one terminal.
- Run commands.py in the other.

### Stopping the programs

Press Control + C in each running terminal.

The host computer must stay awake and connected to the internet.
Closing a terminal stops the program running inside it.

## 12. Start it again another day

Open the mcad-bot folder in VS Code and open a terminal.

On macOS or Linux, activate the environment:

```bash
source .venv/bin/activate
```

Then choose automatic alerts:

```bash
python bot.py
```

Or the command listener:

```bash
python commands.py
```

On Windows PowerShell, choose automatic alerts:

```powershell
.\.venv\Scripts\python.exe bot.py
```

Or the command listener:

```powershell
.\.venv\Scripts\python.exe commands.py
```

Start only one command listener for your dedicated test bot.

You do not need to repeat Telegram setup.

## 13. Get project updates

Stop the running bot with Control + C.

From the project folder, run:

```bash
git pull
```

Update dependencies.

On macOS or Linux:

```bash
source .venv/bin/activate
```

```bash
python -m pip install -r requirements.txt
```

On Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Then start bot.py again.

If git pull reports conflicting local changes, ask for help
before deleting or overwriting anything.

## Troubleshooting

### A command is not recognised

After installing tools, close and reopen your terminal.
Check that you followed the instructions for your operating system.

### No module named requests, dotenv, or feedparser

Repeat the dependency installation commands in section 4.
Make sure VS Code is using the .venv interpreter.

### The setup script cannot find my message

Run setup_telegram.py again.

Send the new code to the correct bot before pressing Enter.
Ensure nobody else is running the setup script simultaneously.

### The Telegram test fails

Check that:

- You pressed Start in the bot's Telegram chat.
- .env is beside bot.py.
- The token is current and copied correctly.
- setup_telegram.py saved your chat ID.
- You saved .env after editing it.

Do not paste your token into an issue or screenshot.

### No incident links arrive

Run the connection test in section 8.

If it works, Telegram is configured correctly.
The current news feed may simply contain no matching reports.

### Could not retrieve the news feed

Check your internet connection and try again later.
The source may be temporarily unavailable or restricting requests.

### Sending history cannot be read

Stop the bot and ask for help checking sent_links.json.
Deleting it can cause previously sent links to be sent again.

### /latest does not reply

Check that the designated host is running commands.py, not only bot.py.

If the listener stopped, read the terminal error.

If Telegram rejects requests, confirm that:

- Only one copy of commands.py is running.
- Nobody is running setup_telegram.py.
- The dedicated test token is current.

If archive retrieval fails, try again later. The website may be
unavailable, restrict requests, or have changed its layout.

## Project files

| File              | Purpose                                               |
| ----------------- | ----------------------------------------------------- |
| bot.py            | Sends Telegram messages and runs scheduled RSS checks |
| commands.py       | Listens for /latest, /start, and /help                |
| archive.py        | Retrieves matching reports from the Port news archive |
| news.py           | Reads the recent RSS feed                             |
| filters.py        | Filters RSS articles using maritime keywords          |
| setup_telegram.py | Finds and saves your private chat ID                  |
| requirements.txt  | Lists Python dependencies                             |
| .env.example      | Configuration template with placeholders              |
| .env              | Private settings, excluded from Git                   |
| sent_links.json   | Automatic alert history, excluded from Git            |

The history file is created after the first article link is sent.
The connection test does not create it.

## Original prototype limitations

- This is a keyword-based prototype, not an AI classifier.
- It checks titles and feed summaries, not full article text.
- It can miss incidents or flag irrelevant reports.
- It checks one source's recent feed, not its full archive.
- Different links about the same incident may be sent separately.
- Sending history is local to each computer.
- Do not run two copies using the same destination chat.
- A crash between sending and saving history can cause a repeat.
- The original prototype documentation recorded macOS testing. That historical
  result does not establish current Windows, Linux or integrated application coverage.

These standalone scripts do not implement the current review queue. Matching
links are unverified and require human review before inclusion in MCAD.

## Historical shared token and current security guidance

The original team experiment used a shared bot token and different personal chat
IDs. This is no longer the recommended setup for the integrated application.
Use a separate test bot for historical prototype testing and do not reuse the
hosted token in local scripts.

Anyone who possesses a bot token can control that bot and may access incoming
bot updates. Treat the token like a password and never commit or expose it.
If a token is exposed, the bot owner should revoke it through BotFather and
update the affected environment configuration with the replacement. See
[Telegram bot security guidance](https://core.telegram.org/bots/features#botfather).
