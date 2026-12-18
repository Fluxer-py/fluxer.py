---
icon: lucide/power
---

# Running your bot

How a client starts, connects, reconnects and stops, and how to run it next to
other asyncio code. Everything here works the same for
[`Client`][fluxer.Client], [`Bot`][fluxer.ext.commands.Bot] and the
[sharded clients](sharding.md).

## `run()`

[`run()`][fluxer.Client.run] is the simplest way to start. It blocks until the
bot stops:

```py
import os

bot.run(os.environ["FLUXER_TOKEN"])
```

It sets up console logging, creates an event loop with `asyncio.run()`, calls
`start()`, and closes the client when it stops, including on Ctrl+C. Its
logging arguments (`log_level`, `log_handler`, `root_logger`, `use_rich`) are on
the [Logging](logging.md) page.

Don't call `run()` from code that is already inside an event loop, such as an
`async def` function. Use `start()` there.

## `start()`

[`start()`][fluxer.Client.start] is the async version of `run()`, for when you
manage the event loop yourself:

```py
import asyncio
import os

import fluxer

bot = fluxer.Bot(command_prefix="!")

async def main():
    fluxer.utils.setup_logging()            # run() would do this for you
    await bot.load_extension("cogs.admin")
    await bot.start(os.environ["FLUXER_TOKEN"])

asyncio.run(main())
```

`start()` finds the instance's API and gateway URLs, calls `setup_hook()`,
connects to the gateway and handles events until the client closes. When it
returns or raises, it calls `close()` for you.

## `setup_hook`

[`setup_hook()`][fluxer.Client.setup_hook] runs once per `start()`, after the
HTTP session is ready and before the gateway connects. API calls work in it,
but no event has arrived yet. It's the place to load extensions, start
background tasks (see [fluxer.ext.tasks](../ext/tasks.md)) and open database
connections:

```py
class MyBot(fluxer.Bot):
    async def setup_hook(self):
        await self.load_extension("cogs.admin")
        self.db = await open_database()

bot = MyBot(command_prefix="!")
```

!!! warning
    Don't call `await self.wait_until_ready()` inside `setup_hook`. The gateway
    connects only after `setup_hook` returns, so it would wait forever.

## Next to other asyncio code

`start()` is an ordinary coroutine, so it can run next to a web server, a
second bot or any other task:

```py
async def main():
    await asyncio.gather(
        bot.start(os.environ["FLUXER_TOKEN"]),
        run_web_server(),
    )

asyncio.run(main())
```

Code that needs the bot's cache should wait for it first:

```py
async def report_guilds():
    await bot.wait_until_ready()
    print(f"In {len(bot.guilds)} guilds")
```

`bot.is_ready()` and `bot.is_closed()` tell you the current state without
waiting.

## Stopping

[`close()`][fluxer.Client.close] stops the bot. It cancels running event
handlers and pending `wait_for()` calls, disconnects from voice, closes the
gateway and the HTTP session, and clears the cache. `start()` (and `run()`)
then return:

```py
@bot.command()
@commands.is_owner()
async def shutdown(ctx):
    await ctx.send("Bye!")
    await bot.close()
```

## Reconnects and retries

When the gateway connection drops, the client reconnects on its own and
resumes the session when it can, so you don't miss events.
`on_disconnect`, `on_connect` and `on_resumed` tell you when that happens; see
the [Events](events.md#connection) page.

Failed HTTP requests are retried too. Two client arguments control it:

| Argument | Default | Meaning |
| --- | --- | --- |
| `max_retries` | `5` | How many times a request is retried after a rate limit (429), a server error (5xx) or a connection error. `0` turns retries off. |
| `retry_forever` | `False` | Keep retrying requests that are safe to resend, with no limit. |

```py
bot = fluxer.Bot(command_prefix="!", max_retries=2)
```

## Other Fluxer instances

By default the client connects to the official instance at `fluxer.com`. Pass
`instance_url` to connect to another one; the client reads its
`/.well-known/fluxer` document to find the API and gateway:

```py
bot = fluxer.Bot(command_prefix="!", instance_url="https://chat.example.org")
```

More on the [Library overview](overview.md#connections-and-presence) page.

## Things to know

- There is no `async with bot:`. Call `start()`, and `close()` if you need to
  stop it early; `start()` already closes the client when it returns.
- `start()` doesn't set up logging. Call `fluxer.utils.setup_logging()` first,
  or configure the `logging` module yourself.
- `LoginFailure` exists but isn't raised yet, so don't rely on catching it for
  a wrong token.
- After Ctrl+C, `run()` logs "Bot stopped by KeyboardInterrupt" and returns
  normally, so code after it still runs.
- A retried request that changes something (sending a message, for example)
  can't be guaranteed to happen exactly once.
