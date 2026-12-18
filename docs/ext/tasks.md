---
icon: lucide/timer
---

# fluxer.ext.tasks

`fluxer.ext.tasks` runs a coroutine over and over in the background, with a
fixed pause between runs. Use it for periodic work such as status updates,
cleanup jobs or polling an external service. It works like the
equivalent `ext.tasks`, but is smaller: see [Things to know](#things-to-know). For exact
signatures, see the [API reference](../api/ext/tasks.md).

## Creating a loop

Decorate a coroutine function with [tasks.loop][fluxer.ext.tasks.loop]. The
result is a [Loop][fluxer.ext.tasks.Loop]; call `start()` to run it.

```py
from fluxer.ext import commands, tasks

class MyBot(commands.Bot):
    async def setup_hook(self):
        post_stats.start()

bot = MyBot(command_prefix="!")

@tasks.loop(minutes=5)
async def post_stats():
    channel = bot.get_channel(STATS_CHANNEL_ID)
    await channel.send(f"{len(bot.guilds)} guilds")
```

The interval is the sum of `seconds`, `minutes` and `hours`, so
`tasks.loop(minutes=1, seconds=30)` waits 90 seconds. With all three at 0 the
next run starts as soon as the previous one ends.

The first run starts right away. The pause is measured from the end of one run
to the start of the next, so a run that takes 10 seconds in a 60-second loop
starts a new run every 70 seconds. Loops don't follow the clock.

`count` limits the number of runs:

```py
@tasks.loop(seconds=10, count=6)
async def countdown():
    print(countdown.current_loop)   # 0, 1, ... 5
```

Arguments given to `start()` are passed to every run:

```py
@tasks.loop(hours=1)
async def remind(channel):
    await channel.send("Drink some water.")

remind.start(channel)
```

`start()` needs a running event loop, so call it from `setup_hook`, a cog's
`cog_load`, a command or an event, not at import time.

## Starting and stopping

| Method | What it does |
| --- | --- |
| [start(*args, **kwargs)][fluxer.ext.tasks.Loop.start] | Start the loop in a new asyncio task and return it. Raises `RuntimeError` if it's already running |
| [cancel()][fluxer.ext.tasks.Loop.cancel] | Cancel the task. The current run is interrupted |
| [stop()][fluxer.ext.tasks.Loop.stop] | Same as `cancel()` |
| [is_running()][fluxer.ext.tasks.Loop.is_running] | Whether the task was started and hasn't finished |
| [get_task()][fluxer.ext.tasks.Loop.get_task] | The asyncio task from the last `start()`, or `None` |
| [failed()][fluxer.ext.tasks.Loop.failed] | Whether any run has raised an exception |
| [current_loop][fluxer.ext.tasks.Loop.current_loop] | How many runs have completed |

You can also call the loop like the function it wraps, `await post_stats()`,
to run it once outside the loop.

```py
@bot.command()
async def stats(ctx: commands.Context, action: str):
    if action == "stop":
        post_stats.cancel()
    elif action == "start" and not post_stats.is_running():
        post_stats.start()
```

[Loop.restart][fluxer.ext.tasks.Loop.restart] cancels the running task and
starts the loop again once the cancellation has finished (after `after_loop`
has run). If the loop isn't running, it just starts it. A new run starts with
`current_loop` at 0 and `failed()` cleared.

## Before and after the loop

[before_loop][fluxer.ext.tasks.Loop.before_loop] registers a coroutine that
runs once, before the first run. The usual use is waiting for READY, so the
cache is filled:

```py
@post_stats.before_loop
async def before_post_stats():
    await bot.wait_until_ready()
```

[after_loop][fluxer.ext.tasks.Loop.after_loop] registers a coroutine that runs
once when the loop ends, whether it finished its `count`, was cancelled, or
stopped on an error:

```py
@post_stats.after_loop
async def after_post_stats():
    print("stats loop ended")
```

Don't wait for READY in `setup_hook` itself; it runs before the Gateway
connects. Starting a loop there is fine, because `before_loop` does the waiting
inside the loop's own task.

## Handling errors

What happens when a run raises depends on `reconnect` (default `True`):

- `reconnect=True`: the loop carries on with the next run.
- `reconnect=False`: the loop ends and the exception is stored on its task.

In both cases the [error][fluxer.ext.tasks.Loop.error] handler, if you
registered one, receives the exception first. Without a handler, the exception
is logged with its traceback on the `fluxer.ext.tasks` logger:

```py
import logging

log = logging.getLogger(__name__)

@post_stats.error
async def post_stats_error(error: Exception):
    log.exception("post_stats failed", exc_info=error)
```

Unlike the equivalent, `reconnect=True` keeps the loop going after any exception,
not only connection errors, and there is no `add_exception_type()`.

## Changing the interval

[change_interval][fluxer.ext.tasks.Loop.change_interval] sets a new interval,
used from the next pause on. Parts you leave out become 0:

```py
post_stats.change_interval(minutes=10)
post_stats.change_interval(hours=1, minutes=30)
```

The current values are in `post_stats.seconds`, `minutes` and `hours`.

## Loops in cogs

A loop defined in a cog receives the cog as `self`, and so do its
`before_loop`, `after_loop` and `error` handlers. Start it in
[cog_load][fluxer.ext.commands.Cog.cog_load] and cancel it in
[cog_unload][fluxer.ext.commands.Cog.cog_unload], so reloading the extension
doesn't leave the old loop running. Cogs are covered in
[Cogs](commands/cogs.md).

```py
from fluxer.ext import commands, tasks

class Stats(commands.Cog):
    async def cog_load(self):
        self.post_stats.start()

    async def cog_unload(self):
        self.post_stats.cancel()

    @tasks.loop(minutes=5)
    async def post_stats(self):
        channel = self.bot.get_channel(STATS_CHANNEL_ID)
        await channel.send(f"{len(self.bot.guilds)} guilds")

    @post_stats.before_loop
    async def before_post_stats(self):
        await self.bot.wait_until_ready()

    @post_stats.error
    async def post_stats_error(self, error):
        print(f"post_stats failed: {error!r}")

async def setup(bot):
    await bot.add_cog(Stats(bot))
```

The first time you read `self.post_stats`, the loop is bound to the cog and
stored on it, so every later `self.post_stats` is the same loop: `cancel()` in
`cog_unload` stops the loop `cog_load` started. Each cog instance gets its own
loop. In the class body, decorators such as `@post_stats.before_loop` refer to
the loop itself, so they work as shown.

## Things to know

- There is no `time=` argument: loops can't run at set times of day. Run a
  loop every minute and check the time yourself, or compute the delay and
  `asyncio.sleep` in a `before_loop`.
- There is no `next_iteration`, `is_being_cancelled()`, `add_exception_type()`
  or `remove_exception_type()`.
- `stop()` cancels the task like `cancel()`. The equivalent lets the current
  run finish first.
- `count` must be at least 1, and the interval can't be negative; both raise
  `ValueError`. `before_loop`, `after_loop` and `error` raise `TypeError` for a
  function that isn't `async def`.
- After the last run of a loop with `count`, the loop still waits one full
  interval before it ends and `after_loop` runs.
- The `loop` argument of `tasks.loop()` is accepted and ignored. Loops always
  run on the running asyncio event loop.
- A loop only runs while the bot's event loop runs. Nothing persists across
  restarts, and `current_loop` starts from 0 again.
- Fluxer rate limits apply to what the loop does. Keep intervals that send
  messages or edit things reasonable.
