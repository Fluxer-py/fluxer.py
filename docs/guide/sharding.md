---
icon: lucide/split
---

# Sharding

One bot connection to the Fluxer Gateway can hold at most **2,500 guilds**. A
bot in more guilds is disconnected with close code `4011` ("Sharding required")
and fluxer.py stops. Sharding splits the bot's guilds across several Gateway
connections, called shards.

Most bots never need it. If yours is in fewer than 2,000 guilds, keep using a
plain `Client` or `Bot`.

## How Fluxer splits guilds

Each guild belongs to exactly one shard:

```py
shard_id = (guild_id >> 22) % shard_count
```

A shard only receives events for the guilds it owns. Events that have no guild,
such as direct messages, relationship and call events, and updates to the bot's
own account, arrive **only on shard 0**. Make sure some process runs shard 0.

`guild.shard_id` tells you which shard owns a guild.

## Run every shard in one process

`AutoShardedClient` (and `commands.AutoShardedBot`) start every shard for you
and work like a normal client: guild commands such as
`request_guild_members()` and voice connections go through the shard that owns
the guild.

```py
import fluxer
from fluxer.ext import commands

bot = commands.AutoShardedBot(command_prefix="!")


@bot.event
async def on_shard_ready(shard_id):
    print(f"Shard {shard_id} is ready")


@bot.event
async def on_ready():
    print(f"All {bot.shard_count} shards are ready")


bot.run("TOKEN")
```

Without `shard_count`, the bot counts its guilds when it starts and picks the
smallest shard count that keeps every shard at **2,000 guilds or fewer**. That
leaves room for each shard to grow before it reaches Fluxer's 2,500 limit.
Fluxer's `GET /gateway/bot` always recommends 1 shard, so fluxer.py doesn't
rely on it alone. Restart the bot from time to time as it grows, or pass a
`shard_count` yourself:

```py
bot = commands.AutoShardedBot(command_prefix="!", shard_count=4)
```

Shards start one after another: each one waits for the previous shard's Ready,
for at most `shard_connect_timeout` seconds (180 by default).

### Shard information

| Member | Description |
| --- | --- |
| `shard_count` | Total shards. |
| `shard_ids` | The shards this process runs, or `None` for all of them. |
| `shards` | A `{shard_id: ShardInfo}` mapping. |
| `get_shard(shard_id)` | One `ShardInfo`, or `None`. |
| `latency` | Average heartbeat round trip of the shards, in seconds. |
| `latencies` | `(shard_id, latency)` pairs. |
| `change_presence(..., shard_id=None)` | Updates every shard, or only `shard_id`. |

`ShardInfo` has `id`, `shard_count`, `latency`, `is_closed()`, and the
coroutines `disconnect()`, `reconnect()` and `connect()`. Disconnecting one
shard leaves the others running.

If a shard is closed with a code that can't be retried, such as `4011`, the whole
client closes.

## Split shards across processes

One IP address can keep at most **256** Gateway connections open, so one
process runs at most 256 shards. For more, or to spread the load over several
machines, give each process its own `shard_ids` and the same `shard_count`:

```py
# Process 1
bot = commands.AutoShardedBot(command_prefix="!", shard_count=8, shard_ids=[0, 1, 2, 3])
# Process 2
bot = commands.AutoShardedBot(command_prefix="!", shard_count=8, shard_ids=[4, 5, 6, 7])
```

To run exactly one shard per process, a plain `Client` or `Bot` takes
`shard_id` and `shard_count`:

```py
bot = commands.Bot(command_prefix="!", shard_id=0, shard_count=8)
```

Each process only caches the guilds of its own shards, and only the process
running shard 0 receives direct messages.

## Shard events

| Event | Arguments | Notes |
| --- | --- | --- |
| `on_shard_connect` | `shard_id` | The shard's socket opened. |
| `on_shard_disconnect` | `shard_id` | The shard's socket closed. |
| `on_shard_ready` | `shard_id` | The shard received Ready. |
| `on_shard_resumed` | `shard_id` | The shard resumed its session. |

These fire only on `AutoShardedClient` and `AutoShardedBot`. `on_connect`,
`on_disconnect` and `on_resumed` still fire for every shard, and `on_ready`
fires once, after every shard of the process has received Ready.
