---
icon: lucide/webhook
---

# Webhooks

A webhook posts messages into one guild channel under its own name and avatar,
without a bot connection. This page covers creating webhooks, sending and
editing their messages, and the GitHub and Slack callbacks. Posting into
threads and forums is on the [Threads](threads.md#webhooks) page, and follower
webhooks on the [Messages](messages.md#following) page.

## Getting a webhook

The client creates and fetches webhooks by ID. These methods take the IDs as
strings:

```py
webhook = await bot.create_webhook(str(channel.id), name="Build bot")

webhook = await bot.fetch_webhook(str(webhook_id))
webhooks = await bot.fetch_channel_webhooks(str(channel.id))
webhooks = await bot.fetch_guild_webhooks(str(guild.id))
```

`create_webhook()` also takes an `avatar` as a base64 string or data URI. A
[Webhook][fluxer.Webhook] has a `name`, `channel_id`, `guild_id`, `user` (its
creator), `avatar_hash`, `type` and `token`.

### From a URL

[Webhook.from_url][fluxer.Webhook.from_url] builds a handle from a webhook URL
(`.../webhooks/<id>/<token>`). The handle only knows the ID and token, and it
needs an [HTTPClient][fluxer.HTTPClient] to send requests, so a script can use
a webhook without starting a bot:

```py
import fluxer

async with fluxer.HTTPClient(token) as http:
    webhook = fluxer.Webhook.from_url(url, http=http)
    await webhook.send("Deploy finished")
```

Token routes never send the client's token, so the handle can post, edit and
delete with the webhook token alone. The client's API URL must match the
webhook URL's API base, or requests raise `ValueError`; pass `api_url=` to
`HTTPClient` for another instance.

## Sending messages

[Webhook.send][fluxer.Webhook.send] posts a message. `username` and
`avatar_url` override the webhook's name and avatar for that message only:

```py
await webhook.send("Hello!")
await webhook.send(
    "Build #42 passed",
    username="CI",
    avatar_url="https://example.com/ci.png",
)
```

Embeds go in `embeds` as dicts, so convert an `Embed` with `to_dict()`. Files
work as in `Channel.send()`:

```py
embed = fluxer.Embed(title="Release v2.0", color=0x2ECC71)
await webhook.send(embeds=[embed.to_dict()])

await webhook.send("Logs", file=fluxer.File("build.log"))
await webhook.send(files=[fluxer.File("a.png"), fluxer.File("b.png")])
```

By default `send()` returns `None`. Pass `wait=True` to get the created
[WebhookMessage][fluxer.WebhookMessage]:

```py
message = await webhook.send("Deploying...", wait=True)
```

`send()` also takes `allowed_mentions`, `sticker_ids` (up to 3), `flags`, a
`nonce` and a `message_reference` to reply to a message in the webhook's
channel. When you leave out `allowed_mentions` the client's default applies,
and without one nobody is notified.

## Editing and deleting messages

A `WebhookMessage` remembers the webhook's token, so its `edit()` and
`delete()` go through the webhook and need no permissions. Only the fields you
pass change:

```py
message = await webhook.send("Deploying...", wait=True)
await message.edit(content="Deployed")
await message.edit(embeds=[embed.to_dict()])    # an empty list removes them
await message.delete()
```

With only a message ID, use the webhook instead:

```py
message = await webhook.fetch_message(message_id)
await webhook.edit_message(message_id, content="Updated")
await webhook.delete_message(message_id)
```

A webhook can only fetch, edit and delete its own messages. Forwards can't be
edited, and Fluxer ignores `allowed_mentions` on edits.

`message.timestamp` and `message.edited_timestamp` are the raw ISO 8601
strings, and a `WebhookMessage` has no `created_at` like a regular `Message`.
Convert them with [parse_time][fluxer.utils.parse_time]:

```py
sent_at = fluxer.utils.parse_time(message.timestamp)
```

## Threads and forums

`send()`, `fetch_message()`, `edit_message()` and `delete_message()` take
`thread=` to work in a thread of the webhook's channel. A webhook in a forum or
media channel must pass `thread=` or create a post with `thread_name=` (and
optionally `applied_tags=`):

```py
await webhook.send("Build passed", thread=thread)
await webhook.send("New report", thread_name="Crash on startup", applied_tags=[tag])
```

A `WebhookMessage` sent or fetched with a thread keeps editing in it. See
[Threads](threads.md#webhooks) for more.

## Editing and deleting webhooks

```py
webhook = await webhook.edit(name="Deploy bot")
await webhook.edit(avatar=None)                  # back to the default avatar
await webhook.edit(channel_id=other_channel.id)  # move within the guild

await webhook.delete(reason="No longer needed")
```

`edit()` returns the updated webhook. A handle from a URL edits and deletes
through its token, so it needs no permissions, but it can't move the webhook
and its `reason` is ignored. Messages the webhook already posted stay after it
is deleted.

`on_webhooks_update(channel)` fires when a channel's webhooks change. It doesn't
say how, so fetch them again.

## GitHub and Slack

Fluxer turns GitHub and Slack webhook payloads into embeds itself. You can point
GitHub straight at the webhook's GitHub URL, or forward a payload from your own
code:

```py
await webhook.execute_github(payload, event="push", delivery=delivery_id)

status = await webhook.execute_slack({"text": "Disk almost full"})
print(status)   # "ok"
```

`event` and `delivery` become the `X-GitHub-Event` and `X-GitHub-Delivery`
headers; a repeated delivery ID within 24 hours posts nothing. Slack posts again
on every call. Both take `thread=`, which a forum or media webhook needs.
`execute_instatus()` does the same for Instatus payloads, but not in forums.

## Follower webhooks

Following an announcement channel creates a webhook of type
`WebhookType.channel_follower`. It has no token, so it can't send, and
`source_guild` and `source_channel` name the followed channel. Deleting it
unfollows. See [Following](messages.md#following).

## Things to know

- Managing webhooks needs `MANAGE_WEBHOOKS` in the channel (and
  `VIEW_CHANNEL`). Sending, editing and deleting messages only needs the token.
- Anyone with the ID and token can post as, edit or delete the webhook. Keep the
  token secret; it never changes.
- A channel can have 15 webhooks and a guild 1,000 by default.
- Names are 1 to 80 characters, both for the webhook and for `username`.
  `avatar_url` must be an `http` or `https` URL, and Fluxer skips it when it
  can't be fetched.
- Rate limits: sending allows 60 requests per minute per webhook, editing and
  deleting messages 30 per minute, and creating webhooks 10 per minute per
  channel.
- `tts` and `favorite_meme_id` are accepted but have no effect on webhook
  messages.
- Equivalents not available yet: `Channel.create_webhook()`,
  `Channel.webhooks()`, `Guild.webhooks()`, `Webhook.url` and the sync
  webhook adapter. Use the client methods above. `WebhookAdapter`,
  `AsyncWebhookAdapter` and `RequestsWebhookAdapter` only exist so old imports
  keep working.
