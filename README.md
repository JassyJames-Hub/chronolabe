# Chronolabe

See where your computer time went, and what your AI worked on. Open source, and everything stays on your Mac.

Time trackers show which apps you used. Chronolabe also shows what your AI coding tools did in that time:

- **Your apps:** which app was in front, and for how long.
- **You and the AI:** when you worked beside it, and when it kept going without you.
- **Projects:** which project and task the AI worked on, and whether it was backend, UI, tests or docs.

## Start it

You need a Mac with Python 3.9 or newer and Apple's command line tools (`xcode-select --install`). There is nothing else to install.

```bash
git clone https://github.com/JassyJames-Hub/chronolabe.git
cd chronolabe
python3 src/chronolabe.py ~/code
```

Replace `~/code` with the folder that holds your projects, one per subfolder. Then open the address it prints. Next time, `python3 src/chronolabe.py` is enough. It records while it runs; Ctrl+C stops it.

## Start it when you log in

```bash
python3 src/chronolabe.py --at-login
```

This builds a small Chronolabe app on your Mac, in the Applications folder in your home folder. It keeps recording in the background and starts again after a crash. Open the app to see your day.

If your projects are in Documents, Desktop or Downloads, your Mac asks once whether Chronolabe may use that folder. It needs this to notice which files change. If you move the Chronolabe folder, run the command again.

To switch it off: `python3 src/chronolabe.py --not-at-login`. Your record stays.

## What it reads and saves

Chronolabe makes no internet connections. Its page is served only to your own Mac, behind a private key.

| | Read | Saved in `data/` |
|---|---|---|
| Apps | Front app, time since your last input, screen locked or not | App names and times |
| AI tools | The logs Claude Code and Codex already keep on your Mac | Task titles, project and file names, times |
| Projects | File names and change times, never what is inside | File names and change times |

It never saves your messages, file contents, keystrokes, window titles or web addresses. Delete the `data` folder to erase everything.

## What it can't tell you

- ChatGPT, Claude chats and other AI tools count only as app time.
- The type of work is worked out from the files that changed. When it is a guess, the page says so, and you can correct it.
- If you edit a file in a project while the AI works there, that change can count as the AI's.
- Silent gaps longer than 10 minutes in Claude Code are left out of AI time. Codex tasks count from start to finish.

This is an early version, tried on one Mac so far.

## Tests

```bash
python3 tests/test_chronolabe.py
```

## Credits and licence

Chronolabe is under the [Mozilla Public License 2.0](LICENSE), the same licence as [ActivityWatch](https://github.com/ActivityWatch/activitywatch), which inspired it. It uses two unmodified files from ActivityWatch's `aw-core` to merge app activity, and the drawing engine from Hairline by Lucas Marques (MIT) for the dial. Details are in [vendor/SOURCE.txt](vendor/SOURCE.txt). Chronolabe is not affiliated with ActivityWatch.
