---
icon: lucide/folder-code
---

# Examples

Complete example bots live in the
[`examples/`](https://github.com/Fluxer-py/fluxer.py/tree/rework/examples)
folder of the repository. Copy one as a starting point for your own bot.

## Bots

| Example | Shows |
| --- | --- |
| [`bot_basic`](https://github.com/Fluxer-py/fluxer.py/tree/rework/examples/bot_basic) | A `fluxer.Bot` with events and commands, cogs loaded as extensions, cog commands and listeners, and permission checks. Starts with `bot.start()` from `asyncio.run()`. |
| [`bot_subclassed`](https://github.com/Fluxer-py/fluxer.py/tree/rework/examples/bot_subclassed) | The same features in a `fluxer.Bot` subclass: commands and listeners defined on the class, and cogs loaded in `setup_hook()`. Starts with `bot.run()`. |

To run one:

1. Copy the example's folder somewhere on your computer and open a terminal in
   it.
2. Create and activate a virtual environment (see
   [Installation](installation.md)).
3. Install its dependencies with `pip install -r requirements.txt`. This
   installs the rework from GitHub.
4. Set the `FLUXER_TOKEN` environment variable to your bot token.
5. Run `python main.py`.

Both read an optional `PREFIX` (default `!`) and `LOG_LEVEL` (default `INFO`)
from the environment too.

## HTTP-only scripts

Two small scripts use [`HTTPClient`][fluxer.HTTPClient] directly, without
connecting to the gateway:

| Script | Shows |
| --- | --- |
| [`display_names.py`](https://github.com/Fluxer-py/fluxer.py/blob/rework/examples/display_names.py) | Fetching a user and reading their username and display name. |
| [`test_member.py`](https://github.com/Fluxer-py/fluxer.py/blob/rework/examples/test_member.py) | Fetching a guild member and reading their nickname and roles. |

Run them from the repository root with `FLUXER_TOKEN` set, for example
`python examples/test_member.py <guild_id> <user_id>`.

## More

- The [Your first bot](quick-start.md) page builds a small bot step by step.
- For paginated embeds, see the `fluxer-ext-menus` package.
