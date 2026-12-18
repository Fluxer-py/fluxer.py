"""The `Embed` builder and its parts (author, footer, fields, media, provider)."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import datetime, timezone
from typing import Any, TypeVar

_T = TypeVar("_T")


def _known(cls: type[_T], data: dict[str, Any]) -> _T:
    """Build a dataclass from the payload keys it declares, ignoring the rest."""
    names = {f.name for f in fields(cls)}  # type: ignore[arg-type]
    return cls(**{key: value for key, value in data.items() if key in names})


def _dump(value: Any) -> dict[str, Any]:
    """Serialize an embed part, dropping unset (None) keys."""
    if isinstance(value, dict):
        return value
    return {
        f.name: getattr(value, f.name)
        for f in fields(value)
        if getattr(value, f.name) is not None
    }


@dataclass(slots=True)
class EmbedAuthor:
    """The author block shown at the top of an embed.

    An embed without an author has an empty `EmbedAuthor`: it is falsy and every
    attribute is `None`, so ``embed.author.name`` never raises. Set one with
    `Embed.set_author()`.

    Attributes:
        name: The author name (1-256 characters when sending).
        url: The link opened when the author name is clicked, or `None`.
        icon_url: The URL of the small icon next to the author name, or `None`.
        proxy_icon_url: The icon URL through the Media Proxy. Only set on
            received embeds; Fluxer ignores it when sending.
    """

    name: str | None = None
    url: str | None = None
    icon_url: str | None = None
    proxy_icon_url: str | None = None

    def __bool__(self) -> bool:
        """Return whether any field is set; an empty author is falsy."""
        return any(getattr(self, f.name) is not None for f in fields(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EmbedAuthor:
        """Build an author from an embed author payload.

        Unknown keys are ignored.

        Args:
            data: The embed author payload.

        Returns:
            The parsed author.
        """
        return _known(cls, data)

    def to_dict(self) -> dict[str, Any]:
        """Convert the author to an embed author payload.

        Returns:
            A dict with the fields that are set; `None` fields are left out.
        """
        return _dump(self)


@dataclass(slots=True)
class EmbedFooter:
    """The footer block shown at the bottom of an embed.

    An embed without a footer has an empty, falsy `EmbedFooter` whose attributes
    are all `None`. Set one with `Embed.set_footer()`.

    Attributes:
        text: The footer text (1-2,048 characters when sending).
        icon_url: The URL of the small icon next to the footer text, or `None`.
        proxy_icon_url: The icon URL through the Media Proxy. Only set on
            received embeds; Fluxer ignores it when sending.
    """

    text: str | None = None
    icon_url: str | None = None
    proxy_icon_url: str | None = None

    def __bool__(self) -> bool:
        """Return whether any field is set; an empty footer is falsy."""
        return any(getattr(self, f.name) is not None for f in fields(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EmbedFooter:
        """Build a footer from an embed footer payload.

        Unknown keys are ignored.

        Args:
            data: The embed footer payload.

        Returns:
            The parsed footer.
        """
        return _known(cls, data)

    def to_dict(self) -> dict[str, Any]:
        """Convert the footer to an embed footer payload.

        Returns:
            A dict with the fields that are set; `None` fields are left out.
        """
        return _dump(self)


@dataclass(slots=True)
class EmbedField:
    """A name/value field in an embed.

    Add fields with `Embed.add_field()`; read them from `Embed.fields`.

    Attributes:
        name: The field's name (1-256 characters when sending).
        value: The field's value (at most 1,024 characters when sending).
        inline: Whether the field shows side by side with other inline fields.
    """

    name: str
    value: str
    inline: bool = False

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EmbedField:
        """Build a field from an embed field payload.

        A missing `name` or `value` becomes an empty string; unknown keys are
        ignored.

        Args:
            data: The embed field payload.

        Returns:
            The parsed field.
        """
        return _known(cls, {"name": "", "value": "", **data})

    def to_dict(self) -> dict[str, Any]:
        """Convert the field to an embed field payload.

        Returns:
            A dict with `name`, `value` and `inline`.
        """
        return _dump(self)


@dataclass(slots=True)
class EmbedProvider:
    """The site a link preview embed came from.

    Only link previews that Fluxer builds have a provider; you can't send one.
    An embed without a provider has an empty, falsy `EmbedProvider` whose
    attributes are all `None`.

    Attributes:
        name: The site's name, or `None`.
        url: The site's URL, or `None`.
    """

    name: str | None = None
    url: str | None = None

    def __bool__(self) -> bool:
        """Return whether any field is set; an empty provider is falsy."""
        return any(getattr(self, f.name) is not None for f in fields(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EmbedProvider:
        """Build a provider from an embed provider payload.

        Unknown keys are ignored.

        Args:
            data: The embed provider payload.

        Returns:
            The parsed provider.
        """
        return _known(cls, data)

    def to_dict(self) -> dict[str, Any]:
        """Convert the provider to an embed provider payload.

        Returns:
            A dict with the fields that are set; `None` fields are left out.
        """
        return _dump(self)


@dataclass(slots=True)
class EmbedMedia:
    """An image, thumbnail, video or audio item in an embed.

    Media an embed doesn't have is an empty, falsy `EmbedMedia` whose attributes
    are all `None`. When sending, only `url` is used; everything else is filled
    in by Fluxer on received embeds.

    Attributes:
        url: The media URL. When sending an image or thumbnail it can also be
            ``attachment://<filename>`` for a file uploaded with the same
            message.
        proxy_url: The media URL through the Media Proxy, set on received
            embeds.
        width: The width in pixels, or `None`.
        height: The height in pixels, or `None`.
        duration: The video or audio length in seconds, or `None`.
        description: The media's alt text, or `None`.
        content_type: The media type, such as `image/png`, or `None`.
        content_hash: A hash of the media content, or `None`.
        placeholder: An encoded placeholder image shown while the media loads,
            or `None`.
        flags: The raw media flags (`CONTAINS_EXPLICIT_MEDIA` and `IS_ANIMATED`
            from the attachment flags), or `None`.
    """

    url: str | None = None
    proxy_url: str | None = None
    width: int | None = None
    height: int | None = None
    duration: int | None = None
    description: str | None = None
    content_type: str | None = None
    content_hash: str | None = None
    placeholder: str | None = None
    flags: int | None = None

    def __bool__(self) -> bool:
        """Return whether any field is set; empty media is falsy."""
        return any(getattr(self, f.name) is not None for f in fields(self))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EmbedMedia:
        """Build media from an embed media payload.

        Unknown keys are ignored.

        Args:
            data: The embed media payload.

        Returns:
            The parsed media.
        """
        return _known(cls, data)

    def to_dict(self) -> dict[str, Any]:
        """Convert the media to an embed media payload.

        Returns:
            A dict with the fields that are set; `None` fields are left out.
        """
        return _dump(self)


_PARTS: dict[str, Any] = {}


def _parse_timestamp(value: Any) -> datetime | None:
    """Normalise an embed timestamp to an aware datetime.

    Args:
        value: None, an aware or naive datetime, or an ISO8601 string such as
            the ``2026-08-31T09:14:02.000Z`` form Fluxer returns.

    Returns:
        An aware datetime, or None. Naive datetimes follow the local
        timezone, matching ``fluxer.utils.format_dt``.

    Raises:
        TypeError: If value is neither a datetime nor a string.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        raise TypeError(
            "Embed.timestamp expects a datetime or an ISO8601 string, "
            f"not {type(value).__name__}"
        )
    if parsed.tzinfo is None:
        parsed = parsed.astimezone()
    return parsed


def _part(cls: Any, value: Any) -> Any:
    if value is None:
        return cls()
    return cls.from_dict(value) if isinstance(value, dict) else value


@dataclass
class Embed:
    """A rich embed: a builder for embeds you send and the parsed form of received ones.

    Build one, then pass it to `send(embed=...)`. The `set_*` and `add_field`
    methods return the embed, so calls can be chained. Embeds on received
    messages come from `Message.embeds`, including link previews Fluxer builds.

    `timestamp` is a datetime: ``Embed(timestamp=fluxer.utils.utcnow())`` and
    ``embed.timestamp = datetime.now(timezone.utc)`` both work, and a received
    embed's ISO 8601 string is parsed into a datetime for you.

    Nested parts are typed objects (``embed.author.name``,
    ``embed.fields[0].value``). A part the embed doesn't have is an empty, falsy
    object whose attributes are `None`, so ``embed.footer.text`` is `None`
    instead of raising. Test presence with ``if embed.footer:``. Assigning
    `None` or a dict to a part stores an empty part or the parsed part.

    Example:
        ```python
        embed = Embed(title="Hello", description="World", color=0x5865F2)
        embed.add_field(name="Field 1", value="Value 1")
        embed.set_footer(text="Footer text")
        await channel.send(embed=embed)
        ```

    Attributes:
        title: The title (at most 256 characters when sending), or `None`.
        description: The main text (1-4,096 characters when sending), or `None`.
        url: The link the title opens, or `None`.
        color: The colour of the embed's side bar as an integer such as
            `0x5865F2`, or `None` for the default.
        timestamp: The timestamp shown in the footer, as an aware datetime, or
            `None`. Assign a datetime or an ISO 8601 string and it is
            normalised; naive datetimes are taken as local time. It is sent to
            Fluxer as a UTC ISO 8601 string.
        footer: The footer. Empty and falsy when the embed has none.
        image: The main image. Empty and falsy when the embed has none.
        thumbnail: The thumbnail image. Empty and falsy when the embed has none.
        author: The author block. Empty and falsy when the embed has none.
        fields: The fields, in display order (at most 25 when sending).
        type: The embed type, such as `"rich"` or `"link"`, or `None` on an
            embed you built. Every embed you send is `"rich"`.
        provider: The site a link preview came from. Received only.
        video: The video of a link preview. Received only.
        audio: The audio of a link preview. Received only.
        nsfw: Whether the embed has explicit media, or `None` if not sent.
        html: Sanitised oEmbed markup from a link preview, or `None`.
            Received only.
        html_width: The width of the oEmbed markup in pixels, or `None`.
        html_height: The height of the oEmbed markup in pixels, or `None`.
        children: At most one nested embed that Fluxer generated for a link
            preview, or `None`. Received only.

    Note:
        Fields marked "received only" are stripped when the embed is sent, as
        are the received-only parts of `author`, `footer`, `image` and
        `thumbnail` (such as `proxy_url`). A message can carry up to 10 embeds by
        default (`max_embeds_per_message`).
    """

    title: str | None = None
    description: str | None = None
    url: str | None = None
    color: int | None = None
    timestamp: datetime | None = None
    footer: EmbedFooter = field(default_factory=EmbedFooter)
    image: EmbedMedia = field(default_factory=EmbedMedia)
    thumbnail: EmbedMedia = field(default_factory=EmbedMedia)
    author: EmbedAuthor = field(default_factory=EmbedAuthor)
    fields: list[EmbedField] = field(default_factory=list)

    type: str | None = None
    provider: EmbedProvider = field(default_factory=EmbedProvider)
    video: EmbedMedia = field(default_factory=EmbedMedia)
    audio: EmbedMedia = field(default_factory=EmbedMedia)
    nsfw: bool | None = None
    html: str | None = None
    html_width: int | None = None
    html_height: int | None = None
    children: list[Embed] | None = None

    def __setattr__(self, name: str, value: Any) -> None:
        """Set an attribute, converting nested parts and timestamps.

        Args:
            name: The attribute name.
            value: The new value. For a part, `None` or a dict is converted to
                the part type; `timestamp` is parsed into an aware datetime.
        """
        part = _PARTS.get(name)
        if part is not None:
            value = _part(part, value)
        elif name == "timestamp":
            value = _parse_timestamp(value)
        elif name == "fields":
            value = [_part(EmbedField, item) for item in value or []]
        elif name == "children" and value is not None:
            value = [_part(Embed, item) for item in value]
        object.__setattr__(self, name, value)

    def set_footer(self, *, text: str, icon_url: str | None = None) -> Embed:
        """Set the footer, replacing any existing one.

        Args:
            text: The footer text (1-2,048 characters).
            icon_url: The URL of an icon shown next to the footer text.

        Returns:
            This embed, so calls can be chained.
        """
        self.footer = EmbedFooter(text=text, icon_url=icon_url or None)
        return self

    def set_image(self, *, url: str) -> Embed:
        """Set the main image.

        Args:
            url: The image URL: `http(s)`, or ``attachment://<filename>`` for a
                `png`, `jpg`, `jpeg`, `webp` or `gif` file sent with the same
                message.

        Returns:
            This embed, so calls can be chained.
        """
        self.image = EmbedMedia(url=url)
        return self

    def set_thumbnail(self, *, url: str) -> Embed:
        """Set the thumbnail image.

        Args:
            url: The image URL: `http(s)`, or ``attachment://<filename>`` for a
                `png`, `jpg`, `jpeg`, `webp` or `gif` file sent with the same
                message.

        Returns:
            This embed, so calls can be chained.
        """
        self.thumbnail = EmbedMedia(url=url)
        return self

    def set_author(
        self, *, name: str, url: str | None = None, icon_url: str | None = None
    ) -> Embed:
        """Set the author block, replacing any existing one.

        Args:
            name: The author name (1-256 characters).
            url: The link the author name opens.
            icon_url: The URL of an icon shown next to the author name.

        Returns:
            This embed, so calls can be chained.
        """
        self.author = EmbedAuthor(name=name, url=url or None, icon_url=icon_url or None)
        return self

    def add_field(self, *, name: str, value: str, inline: bool = False) -> Embed:
        """Add a field to the end of the embed.

        Args:
            name: The field name (1-256 characters).
            value: The field value (at most 1,024 characters).
            inline: Whether the field shows side by side with other inline
                fields.

        Returns:
            This embed, so calls can be chained.
        """
        self.fields.append(EmbedField(name=name, value=value, inline=inline))
        return self

    def to_dict(self) -> dict[str, Any]:
        """Convert the embed to its payload form.

        This keeps every field, including received-only ones; sending an embed
        strips those for you.

        Returns:
            A dict with the fields that are set. `timestamp` becomes a UTC ISO
            8601 string and empty parts are left out.
        """
        d: dict[str, Any] = {}
        for key in ("title", "description", "url", "color"):
            value = getattr(self, key)
            if value is not None:
                d[key] = value
        if self.timestamp is not None:
            d["timestamp"] = self.timestamp.astimezone(timezone.utc).isoformat()
        for key in ("footer", "image", "thumbnail", "author"):
            value = getattr(self, key)
            if value:
                d[key] = _dump(value)
        if self.fields:
            d["fields"] = [_dump(item) for item in self.fields]
        for key in (
            "type",
            "nsfw",
            "html",
            "html_width",
            "html_height",
        ):
            value = getattr(self, key)
            if value is not None:
                d[key] = value
        for key in ("provider", "video", "audio"):
            value = getattr(self, key)
            if value:
                d[key] = _dump(value)
        if self.children is not None:
            d["children"] = [
                item.to_dict() if isinstance(item, Embed) else item
                for item in self.children
            ]
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Embed:
        """Build an embed from an embed payload.

        Nested parts and the timestamp are parsed; unknown keys are ignored.

        Args:
            data: The embed payload, such as one from a received message.

        Returns:
            The parsed embed.
        """
        return _known(cls, data)

    def _to_request_dict(self) -> dict[str, Any]:
        data = self.to_dict()
        for key in (
            "type",
            "provider",
            "video",
            "audio",
            "nsfw",
            "html",
            "html_width",
            "html_height",
            "children",
        ):
            data.pop(key, None)
        for key, allowed in {
            "author": {"name", "url", "icon_url"},
            "footer": {"text", "icon_url"},
            "image": {"url"},
            "thumbnail": {"url"},
        }.items():
            if key in data:
                data[key] = {
                    name: value for name, value in data[key].items() if name in allowed
                }
        return data


_PARTS.update(
    footer=EmbedFooter,
    author=EmbedAuthor,
    provider=EmbedProvider,
    image=EmbedMedia,
    thumbnail=EmbedMedia,
    video=EmbedMedia,
    audio=EmbedMedia,
)


__all__ = (
    "Embed",
    "EmbedAuthor",
    "EmbedField",
    "EmbedFooter",
    "EmbedMedia",
    "EmbedProvider",
)
