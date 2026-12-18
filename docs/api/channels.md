---
icon: lucide/hash
---

# Channels

Every channel, from a DM to a forum, is a [`Channel`][fluxer.Channel]. See the [Channels](../guide/channels.md) guide.

!!! info "One class for every channel type"
    `TextChannel`, `VoiceChannel`, `CategoryChannel`, `DMChannel`, `GroupChannel`, `Thread`
    and `ForumChannel` (importable from `fluxer.channel`) are all aliases of `Channel`.
    Check `channel.type` or helpers such as `channel.is_thread` to tell them apart.

::: fluxer.Channel

::: fluxer.models.channel.ChannelFollowerStats
