---
icon: lucide/paperclip
---

# Embeds and files

Build embeds with [`Embed`][fluxer.Embed], upload files with
[`File`][fluxer.File], and read the files people send through
[`Attachment`][fluxer.models.attachment.Attachment]. Embed timestamps, message
flags and expiring URLs are also summed up in the
[Architecture Overview](overview.md#embed-timestamps).

## Building an embed

`Embed` works like the equivalent. The `set_*` methods and `add_field()` return
the embed, so calls can be chained:

```py
embed = fluxer.Embed(
    title="Server status",
    description="Everything is running.",
    url="https://py.fluxer.how",
    color=0x2ECC71,
    timestamp=fluxer.utils.utcnow(),
)
embed.set_author(name=bot.user.name, icon_url=bot.user.display_avatar.url)
embed.add_field(name="Uptime", value="3 days", inline=True)
embed.add_field(name="Latency", value=f"{bot.latency * 1000:.0f} ms", inline=True)
embed.set_thumbnail(url="https://example.com/logo.png")
embed.set_image(url="https://example.com/graph.png")
embed.set_footer(text="Updated")
```

!!! warning "No alt text on embed images"
    Fluxer accepts alt text on embed images and thumbnails, but `Embed` drops
    it: `set_image()` and `set_thumbnail()` take only `url`, and a
    `description` you set on `embed.image` or `embed.thumbnail` isn't sent.

`color` is a plain integer. To use a [`Colour`][fluxer.Colour], pass its value:

```py
colour = fluxer.Colour.from_str("#5865f2")
embed = fluxer.Embed(title="Hi", color=colour.value)   # or int(colour)
```

`timestamp` takes an aware `datetime` or an ISO 8601 string and is always
stored as an aware `datetime`. A naive `datetime` is taken as local time.

## Reading and changing an embed

Parts are typed objects, and a part the embed doesn't have is empty and falsy,
so reading it never raises:

```py
embed = message.embeds[0]
if embed.footer:
    print(embed.footer.text)
print(embed.author.name)          # None when there is no author
for field in embed.fields:
    print(field.name, field.value, field.inline)
```

There are no `remove_field()` or `clear_fields()` helpers. Edit `fields` as a
list, and assign `None` to drop a part:

```py
embed.fields = [f for f in embed.fields if f.name != "Latency"]
embed.fields.insert(0, fluxer.EmbedField(name="Region", value="eu"))
embed.footer = None      # removes the footer
embed.image = None
```

Embeds on received messages can also be link previews Fluxer built
(`embed.type == "link"`), with `provider`, `video`, `audio` and `html` filled
in. Those fields are received only and are stripped when you send the embed
again.

## Dicts

`to_dict()` gives the payload form and `from_dict()` builds an embed from one,
which is handy for embeds stored in a database or a JSON file:

```py
data = embed.to_dict()          # timestamp becomes a UTC ISO 8601 string
copy = fluxer.Embed.from_dict(data)
```

`to_dict()` keeps every field, including received-only ones. `send()` removes
them for you.

## Sending embeds

`send()`, `reply()` and `ctx.send()` take `embed=` for one embed or `embeds=`
for a list:

```py
await channel.send(embed=embed)
await message.reply("Results:", embeds=[first, second])
```

Edits take the same arguments. Pass an empty list to remove every embed:

```py
await message.edit(embed=new_embed)
await message.edit(embeds=[])
```

!!! warning "Webhooks take embed dicts"
    [`Webhook.send`][fluxer.Webhook.send] has no `embed=`, and its `embeds=`
    takes only dicts; an `Embed` object fails. Convert with `to_dict()`. Unlike
    `send()`, it doesn't strip received-only fields, so convert embeds you
    built rather than ones copied from a received message. See
    [Webhooks](webhooks.md).

    ```py
    await webhook.send(embeds=[embed.to_dict()])
    ```

## Sending files

A `File` can come from a path, raw `bytes` or a binary file object:

```py
await channel.send(file=fluxer.File("report.pdf"))

await channel.send(files=[fluxer.File("a.png"), fluxer.File("b.png")])

data = io.BytesIO(b"hello")
await channel.send(file=fluxer.File(data, filename="hello.txt"))

await channel.send(file=fluxer.File(png_bytes, filename="chart.png"))
```

Without `filename`, a path keeps its own name and anything else is sent as
`untitled`, so always name bytes and file objects. `spoiler=True` hides the
file behind a spoiler, and `description=` sets its alt text:

```py
file = fluxer.File("ending.png", spoiler=True, description="The final boss")
await channel.send(file=file)
```

A `File` reads its content the first time it is sent and keeps it in memory, so
you can send the same object again.

### Using an upload in an embed

An embed image or thumbnail can point at a file in the same message with
`attachment://<filename>`. It works for `png`, `jpg`, `jpeg`, `webp` and `gif`
files:

```py
file = fluxer.File(png_bytes, filename="chart.png")
embed = fluxer.Embed(title="Weekly activity")
embed.set_image(url="attachment://chart.png")
await channel.send(embed=embed, file=file)
```

## Attachments on received messages

`message.attachments` is a list of
[`Attachment`][fluxer.models.attachment.Attachment] objects with the file's
`filename`, `size`, `content_type`, `width`, `height`, `description` and
`flags`:

```py
@bot.event
async def on_message(message: fluxer.Message):
    for attachment in message.attachments:
        if attachment.content_type and attachment.content_type.startswith("image/"):
            print(attachment.filename, attachment.width, attachment.height)
        if attachment.is_spoiler():
            print("spoiler")
```

Download one with `read()`, `save()` or `to_file()`:

```py
data = await attachment.read()                 # bytes
await attachment.save("downloads/" + attachment.filename)
await attachment.save(buffer)                  # a binary file object

file = await attachment.to_file()              # ready to send again
await log_channel.send(file=file)
```

`to_file()` keeps the filename, spoiler flag and alt text unless you pass
`filename=`, `spoiler=` or `description=`. All three take `use_cached=True` to
download from `proxy_url` instead of `url`.

### Keeping or removing attachments on edit

`edit(attachments=...)` lists the attachments to keep, as dicts with their ID.
Attachments you leave out are removed. You can't add files in an edit:

```py
keep = [a for a in message.attachments if not a.is_spoiler()]
await message.edit(attachments=[{"id": str(a.id)} for a in keep])
```

### Expiring URLs

When the instance signs attachment URLs, `url` and `proxy_url` stop working
after about a day (a refreshed URL lasts 12 to 24 hours). `url_expires_at`
says when, and is `None` for a URL that isn't signed or doesn't expire. `read()`, `save()` and `to_file()` refresh a URL with less than
an hour left before downloading, so you only need to refresh URLs you keep
yourself:

```py
await attachment.refresh()           # updates url and proxy_url in place
print(attachment.url_expires_at)

fresh = await bot.refresh_attachment_urls(old_url, other_url)
print(fresh[old_url])
```

[`Client.refresh_attachment_urls`][fluxer.Client.refresh_attachment_urls] takes
any number of URLs, sends them 50 at a time and returns a dict from each URL
you passed to its new form. A URL Fluxer returns no new form for maps to
itself. See
[Expiring attachment URLs](overview.md#expiring-attachment-urls).

## Things to know

- Embed limits from Fluxer: title up to 256 characters, description 1 to 4,096,
  up to 25 fields, field name 1 to 256, field value up to 1,024, footer text 1
  to 2,048, author name 1 to 256, and URLs up to 2,048. A message can carry
  `max_embeds_per_message` embeds, 10 by default.
- `Embed` has no `colour` keyword, only `color`, and it doesn't convert a
  `Colour` object: `Embed(color=fluxer.Colour(...))` fails when the embed is
  sent. Pass `colour.value`.
- `Embed` drops alt text on images and thumbnails (see the warning under
  [Building an embed](#building-an-embed)).
- When both `embed=` and `embeds=` are given, `embed` wins and `embeds` is
  ignored. In an edit, `embed=None` changes nothing; use `embeds=[]` to remove
  embeds.
- With `spoiler=True` the uploaded name gets a `SPOILER_` prefix, so an
  `attachment://` URL must use `SPOILER_chart.png`. `file.filename` shows the
  final name.
- When both `file=` and `files=` are given, `files` is ignored.
- `File.close()` does nothing, and neither does leaving a `with File(...)`
  block. A file object you pass in stays open; close it yourself.
- Embeds need `EMBED_LINKS` and files need `ATTACH_FILES` in guild channels.
- A bot can upload files up to the lower of the instance's
  `max_attachment_file_size` and `max_bot_attachment_file_size`, 50 MiB by
  default. The number of files per message is the instance's
  `max_attachments_per_message`.
- fluxer.py sends files inside the message request. Fluxer's separate
  pre-upload flow for large files has no helper yet.
