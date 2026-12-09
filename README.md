# Monthly accomplishments skill for Claude Code

This skill writes a review of your work for one month. It groups your work into 3 to 5 milestones and writes each one as STAR (Situation, Task, Action, Result), CAR (Challenge, Action, Result), or short highlights. Use it to keep a record for performance reviews, so you do not have to remember a year of work at review time.

It reads your issue tracker, your git commits, and, if you connect them, your chat, sent email, documents and meeting notes. It saves the review as a Markdown file. It can also make a Word file, a page in a connected docs tool such as Notion or Confluence, or a OneNote page on Windows.

It works on Windows, macOS and Linux, and with any issue tracker that Claude can reach.

## Example

This is what a review looks like in the highlights format. The facts are made-up sample data.

![Example monthly review in the highlights format](docs/example-highlights.png)

## What you need

- Claude Code (the desktop app or the `claude` command line).
- Python 3.8 or later, for the date check and the Markdown and Word files. It uses no extra packages. Without Python, the skill still writes Markdown, but it cannot make Word files.
- At least one source of work: an issue tracker connector or command-line tool, or git repositories. Chat, email and document connectors are optional.
- Optional, Windows only: the OneNote desktop app, if you want OneNote pages.

## Install

1. Get the folder named `monthly-accomplishments`. Either clone this repo, or download it as a zip from GitHub and unzip it.
2. Move that folder into your personal skills folder:
   - macOS and Linux: `~/.claude/skills/monthly-accomplishments`
   - Windows: `%USERPROFILE%\.claude\skills\monthly-accomplishments`
3. Start a new Claude Code session and type `/monthly-accomplishments setup`.

The setup asks you a few questions: your role, who reads the review, the format, your issue tracker, your git details, the other sources to use, where to save the output, privacy choices, and the schedule. It saves the answers to `~/.config/monthly-accomplishments/config.json`. You can change that file at any time, or run setup again. `config.example.json` in this folder shows every setting.

For the git folders, point to the folders of your repositories, or to a folder that holds only code. Do not point to a large synced drive such as your whole OneDrive or Dropbox. The skill searches every folder under the path you give, and on a large drive this is slow.

## Use

- `/monthly-accomplishments` makes the review for the current month, up to today.
- `/monthly-accomplishments 2026-11` or `/monthly-accomplishments last month` makes it for that month.
- To catch up on several earlier months, ask for each month in turn.

The output goes to the folder you chose (default `~/Documents/Accomplishments`), one file per month, for example `2026-11.md`. The content behind each page is kept in the `.data` subfolder.

## Your edits are safe

If you edit a monthly file and the skill runs again for that month, it does not overwrite your file. It writes the new version next to it as, for example, `2026-11.new.md`, so you can compare and merge. The same applies to Word files, OneNote pages and connected docs pages.

## Run it automatically on the last business day

The skill can work out the last business day of the month itself, using the weekend days and holidays in your config. The scheduler only has to start it at 3 PM on days 26 to 31. On other days it stops at once. The setup can walk you through this. In short:

- Claude desktop app: add a scheduled task with cron `0 15 26-31 * *` and the prompt `/monthly-accomplishments --scheduled`. It runs only while the app is open.
- macOS or Linux: add this line with `crontab -e`:
  `0 15 26-31 * * cd ~ && claude -p "/monthly-accomplishments --scheduled" --allowedTools Bash Read Write Edit Glob Grep >> ~/.config/monthly-accomplishments/last-run.log 2>&1`
- Windows: in a Command Prompt, run
  `schtasks /create /tn "Monthly accomplishments" /sc monthly /d 26,27,28,29,30,31 /st 15:00 /tr "cmd /c claude -p \"/monthly-accomplishments --scheduled\" --allowedTools Bash PowerShell Read Write Edit Glob Grep >> \"%USERPROFILE%\.config\monthly-accomplishments\last-run.log\" 2>&1"`

The macOS, Linux and Windows options need the Claude Code command-line tool (`claude`), signed in. The desktop app alone does not add a `claude` command. Check with `claude --version` in a terminal. Schedulers do not load your normal PATH, so use the full path to `claude`: find it with `command -v claude` (macOS, Linux) or `where claude` (Windows), and put it in place of `claude` above.

Scheduled runs cannot stop to ask for permission, so the commands above allow the tools the skill needs. If you use connectors (issue tracker, chat, email), add their tool names to `--allowedTools` as well, and check that they are connected in the command-line tool, not only in the desktop app. Run the command once by hand first and read the log.

If the computer is off or the app is closed on the last business day, the run is skipped. Run the skill by hand for that month.

## Privacy

- Everything stays on your computer and in the tools you already use. The skill sends nothing to anyone. It does not post, email or change tickets.
- It leaves out personal and social messages, health, family, pay and HR topics, secrets, account numbers, IP addresses and internal addresses.
- It does not name clients, customers or patients unless you allow it in setup.
- Each page ends with a line that says it is a draft made by Claude. Read it and fix anything wrong before you share it.
- It never invents work or numbers. If something is missing, add it yourself, or connect the source it lives in.

## Files

| File | What it is |
| --- | --- |
| `SKILL.md` | The instructions Claude follows. |
| `scripts/accomplishments.py` | Checks the last business day, and writes the Markdown and Word files without overwriting your edits. |
| `scripts/New-OneNotePage.ps1` | Optional, Windows only. Writes the OneNote page. |
| `config.example.json` | Every setting, with example values. |

## Remove

Delete the `monthly-accomplishments` skills folder and `~/.config/monthly-accomplishments`. If you set up a schedule, remove it too: the scheduled task in the app, the line in `crontab -e`, or `schtasks /delete /tn "Monthly accomplishments"` on Windows. Your monthly files stay where they are.
