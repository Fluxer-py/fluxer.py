---
icon: lucide/mic
---

# Voice

Fluxer runs voice over [LiveKit](https://livekit.io/). fluxer.py joins a guild
voice channel through the Gateway, connects to the LiveKit server Fluxer
assigns, and plays audio decoded by FFmpeg. This page covers joining, playing
and leaving, and reading who is in voice. The classes are in the
[Voice](../api/voice.md) reference, and the voice events are on the
[Events](events.md#voice) page. The [Overview](overview.md#voice) has a short
version of this page.

## Installing

Voice needs the `voice` extra, which installs the LiveKit SDK:

```sh
pip install "fluxer.py[voice]"
```

Playing files and URLs also needs an `ffmpeg` executable on your `PATH`, or
passed as `executable=` (see [FFmpeg options](#ffmpeg-options)).

Without the extra, `fluxer.VoiceClient` and `fluxer.FFmpegPCMAudio` are not
exported, importing `fluxer.voice` raises `ImportError`, and joining a voice
channel raises `ImportError` too.

## Connecting

[`Channel.connect()`][fluxer.Channel.connect] joins a guild voice channel and
waits until the LiveKit connection is ready. It takes the client, unlike
the equivalent:

```py
vc = await channel.connect(bot)
vc = await channel.connect(bot, self_deaf=True)   # join deafened
```

[`Client.join_voice()`][fluxer.Client.join_voice] does the same from IDs:

```py
vc = await bot.join_voice(guild_id, channel_id, self_mute=False, self_deaf=True)
```

Both return a [`VoiceClient`][fluxer.voice.VoiceClient]. `connect()` raises
`TypeError` on a channel that isn't a guild voice channel (check
`channel.is_voice_channel`).

To join the voice channel the command author is in, look up their cached voice
state:

```py
voice_clients: dict[int, fluxer.VoiceClient] = {}

@bot.command()
@commands.guild_only()
async def join(ctx: commands.Context):
    state = bot.get_voice_state(ctx.guild.id, ctx.author.id)
    if state is None or state.channel_id is None:
        return await ctx.reply("Join a voice channel first.")
    channel = bot.get_channel(state.channel_id)
    vc = await channel.connect(bot)
    voice_clients[ctx.guild.id] = vc
```

A client has one voice connection per guild. Joining again while one is
connected or still connecting raises `RuntimeError`. fluxer.py has no
`guild.voice_client` or `client.voice_clients`, so keep the `VoiceClient`
yourself, for example in a dict keyed by guild ID as above.

`vc.is_connected`, `vc.channel_id` and `vc.guild_id` describe the connection.

## Playing audio

[`play_file()`][fluxer.voice.VoiceClient.play_file] plays a file or URL with
FFmpeg and returns when it ends:

```py
await vc.play_file("intro.mp3")
await ctx.send("Done playing")
```

[`play()`][fluxer.voice.VoiceClient.play] starts an
[`FFmpegPCMAudio`][fluxer.voice.FFmpegPCMAudio] source in the background and
returns as soon as playback starts, so the bot keeps handling events. It is a
coroutine, so await it:

```py
async def finished(error):
    if error is not None:
        print(f"Playback failed: {error}")
    await channel.send("Track finished")

await vc.play(fluxer.FFmpegPCMAudio("song.mp3"), after=finished)
```

`after` runs when playback ends or is stopped, with the exception that stopped
it or `None`. It can be a plain function or a coroutine function, and it runs on
the bot's event loop, so you can await inside it. Errors it raises are logged.

A client plays one source at a time: `play()` and `play_file()` stop the
current source first.

### Pausing, resuming and stopping

```py
vc.pause()
vc.resume()
await vc.stop()      # stop and unpublish the track; after() gets None

vc.is_playing        # True while a track is published, paused or not
vc.is_paused
```

`pause()` and `resume()` are plain methods. `stop()` is a coroutine.
`is_playing`, `is_paused` and `is_connected` are properties, unlike the
equivalent's methods.

### Your own audio frames

`play()` also takes a LiveKit `livekit.rtc.AudioSource`. fluxer.py publishes it
as a track and you push frames into it yourself with `capture_frame()`. Passing
`after` with one raises `TypeError`, and `pause()` has no effect on them.

```py
from livekit import rtc

source = rtc.AudioSource(48000, 2)
await vc.play(source)
await source.capture_frame(frame)   # an rtc.AudioFrame you built
```

## FFmpeg options

`FFmpegPCMAudio` decodes its input to 16-bit PCM:

```py
source = fluxer.FFmpegPCMAudio(
    "https://example.com/stream.mp3",
    before_options="-ss 30",              # seek to 0:30
    options="-filter:a volume=0.5",       # half volume
)
await vc.play(source)
```

| Argument | Default | Description |
| --- | --- | --- |
| `path` | | A file path, URL or any input FFmpeg reads |
| `executable` | `"ffmpeg"` | The FFmpeg executable name or path |
| `before_options` | `None` | Arguments placed before `-i`, as one shell-style string |
| `options` | `None` | Arguments placed after the input, as one shell-style string |
| `sample_rate` | `48000` | Output sample rate in Hz |
| `num_channels` | `2` | `1` for mono, `2` for stereo |

`play_file()` always uses the defaults. To change them, build an
`FFmpegPCMAudio` and pass it to `play()`.

There is no volume transformer; use an FFmpeg filter in `options` instead.

## Disconnecting

```py
await vc.disconnect()
```

`disconnect()` stops playback, tells Fluxer to drop this voice connection and
closes the LiveKit room. Calling it twice is safe. `Client.close()` also
disconnects every voice client.

A `VoiceClient` is also an async context manager that disconnects on exit,
which suits short one-off playback:

```py
async with await channel.connect(bot) as vc:
    await vc.play_file("announcement.mp3")
# disconnected here
```

!!! warning
    Leaving the `async with` block disconnects right away. Inside it, use
    `play_file()` or wait for playback to end yourself; a background `play()`
    would be cut off as soon as the block ends.

## Voice states

fluxer.py caches every [`VoiceState`][fluxer.VoiceState] the Gateway sends,
from guild data and voice state events:

```py
bot.get_voice_state(guild_id, user_id)       # one user's state, or None
bot.get_guild_voice_states(guild_id)         # every state in a guild
bot.get_channel_voice_states(channel_id)     # every state in a channel
bot.get_channel_voice_user_count(channel_id) # distinct users in a channel
guild.voice_states                           # same as get_guild_voice_states
```

A voice state has `channel_id`, `self_mute`, `self_deaf`, `self_stream`,
`self_video`, the moderator flags `mute` and `deaf`, `suppress` (no `SPEAK`
permission), `is_mobile` and, in guilds, `member`.

Fluxer lets one user hold several voice connections at once, each with its own
state and `connection_id`. So `get_channel_voice_states()` can return more than
one state per user, and `get_voice_state()` returns one of them.
`get_channel_voice_user_count()` counts each user once.

### Voice state events

`on_voice_state_update` fires when a member joins, leaves, moves, or changes
mute, deafen or stream state, once per connection:

```py
@bot.event
async def on_voice_state_update(member, before, after):
    if before.channel_id is None and after.channel_id is not None:
        print(f"{member} joined {after.channel_id}")
    elif before.channel_id is not None and after.channel_id is None:
        print(f"{member} left {before.channel_id}")
    elif before.channel_id != after.channel_id:
        print(f"{member} moved to {after.channel_id}")
```

`member` is a `GuildMember` when the payload or the cache has one, and
otherwise a `User`. Voice states in DM and group DM calls fire no
`on_voice_state_update`; use `on_voice_state_update_data` for those. The full
list is on the [Events](events.md#voice) page.

## Moving, muting and disconnecting members

Moderation goes through [`GuildMember.edit()`][fluxer.GuildMember.edit], as
on the [Guilds and members](guilds-members.md#editing-members) page:

```py
await member.edit(mute=True)                      # needs MUTE_MEMBERS
await member.edit(deaf=True)                      # needs DEAFEN_MEMBERS
await member.edit(channel_id=other_channel.id)    # needs MOVE_MEMBERS
await member.edit(channel_id=None)                # disconnect from voice
```

Fluxer applies these to every connection the member has in the channel. There
is no `move_to()` shortcut.

## Things to know

- Fluxer voice is LiveKit. fluxer.py has no Opus
  encoder, no `AudioSource` or `PCMAudio` classes of its own, no
  `PCMVolumeTransformer`, no `VoiceProtocol` and no audio receiving. Audio goes
  out as a LiveKit microphone track.
- Joining needs `VIEW_CHANNEL` and `CONNECT`; speaking needs `SPEAK`. Without
  `SPEAK` the bot joins with `suppress` set.
- Fluxer answers most refused joins (missing permission, connection limit)
  with nothing at all, so `connect()` then fails after 30 seconds with
  `asyncio.TimeoutError`. A full channel (`user_limit`) gets a Gateway Error
  from Fluxer, but fluxer.py doesn't read it, so that join times out the same
  way.
- A channel that encrypts call media sends an `e2ee_key` with its grant.
  fluxer.py can't use it, and the join fails with `RuntimeError`.
- Peer-to-peer voice channels (`rtc_p2p`) aren't supported.
- A user can hold up to `voice_connection_limit` connections in one channel
  (5 by default).
- Voice in DM and group DM calls isn't supported; `join_voice()` takes a guild.
- `VoiceState.request_to_speak_timestamp` has no Fluxer backing. Fluxer has
  no stage channels and its voice state has no such field, so it is always
  `None`.
