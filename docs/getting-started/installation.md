---
icon: lucide/download
---

# Installation

fluxer.py needs Python 3.10 or newer. Install it in a virtual environment, so
it doesn't clash with other projects:

```sh
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
```

## Installing the rework

These docs cover the rework version, which is installed from GitHub:

```sh
pip install "git+https://github.com/Fluxer-py/fluxer.py.git@rework"
```

With [uv](https://docs.astral.sh/uv/):

```sh
uv add "fluxer.py @ git+https://github.com/Fluxer-py/fluxer.py.git@rework"
```

!!! warning
    `pip install fluxer.py` installs the old 0.4.x release from PyPI, not the
    rework. Most of these docs don't apply to it.

Check that it worked:

```sh
python -c "import fluxer; print(fluxer.__version__)"
```

## Optional extras

| Extra | Adds |
| --- | --- |
| `voice` | LiveKit, for joining voice channels and playing audio |
| `rich` | Prettier console logs (see [Logging](../guide/logging.md)) |

Extras go in square brackets, several at once separated by commas:

```sh
pip install "fluxer.py[voice,rich] @ git+https://github.com/Fluxer-py/fluxer.py.git@rework"
```

### ffmpeg

Playing audio files also needs [ffmpeg](https://ffmpeg.org/) installed
separately and available on your `PATH`:

```sh
brew install ffmpeg          # macOS
sudo apt install ffmpeg      # Debian and Ubuntu
choco install ffmpeg         # Windows, with Chocolatey
```

The [Voice](../guide/voice.md) guide shows how to connect and play audio.

## Your bot token

A bot logs in with its token. Create an application with a bot account in
Fluxer and copy the bot's token. It looks like `<application_id>.<secret>`.

- Fluxer shows the token only once. If you lose it, rotate it to get a new one.
- Rotating the token invalidates the old one right away and disconnects every
  running session that used it.
- Anyone with the token can act as your bot. Keep it out of your source code
  and out of git.

Store it in an environment variable and read it when the bot starts:

```sh
export FLUXER_TOKEN="your-token"      # Windows PowerShell: $env:FLUXER_TOKEN = "your-token"
```

```py
import os

bot.run(os.environ["FLUXER_TOKEN"])
```

Next: [Your first bot](quick-start.md).
