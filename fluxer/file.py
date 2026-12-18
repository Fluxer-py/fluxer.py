"""The `File` class, for attaching files to messages."""

from __future__ import annotations

from pathlib import Path
from typing import Any, BinaryIO


class File:
    """A file to upload with a message or webhook message.

    Pass one to `send(file=...)` or a list to `send(files=...)`. The content is read
    the first time the file is sent and then kept in memory, so the same `File` can
    be sent again. For a file-like object, reading starts at position 0 and the
    original position is restored afterwards.

    Example:
        ```python
        await channel.send(file=fluxer.File("image.png"))

        await channel.send(file=fluxer.File("data.json", filename="config.json"))

        data = io.BytesIO(b"Hello, world!")
        await channel.send(file=fluxer.File(data, filename="hello.txt"))
        ```

    Attributes:
        fp: The source passed in: a path, raw bytes, or a binary file-like object.
        spoiler: Whether the file is sent as a spoiler. When `True`, the upload
            filename gets a ``SPOILER_`` prefix.
        description: The file's description (alt text), or `None` for none.
    """

    def __init__(
        self,
        fp: str | bytes | Path | BinaryIO,
        *,
        filename: str | None = None,
        spoiler: bool = False,
        description: str | None = None,
    ) -> None:
        """Create a file to upload.

        Args:
            fp: What to upload: a path (`str` or `Path`) to read from disk, raw
                `bytes`, or a file-like object opened in binary mode.
            filename: The name to upload the file under. Defaults to the path's
                file name, or ``"untitled"`` when `fp` isn't a path.
            spoiler: Whether to mark the file as a spoiler.
            description: The file's description (alt text).
        """
        self.fp: str | bytes | Path | BinaryIO = fp
        self._filename = filename
        self.spoiler: bool = spoiler
        self.description: str | None = description
        self._data: bytes | None = None
        self._closer: BinaryIO | None = None
        self._original_pos: int | None = None

    @property
    def filename(self) -> str:
        """The name the file is uploaded under, including any ``SPOILER_`` prefix."""
        if self._filename:
            name = self._filename
        elif isinstance(self.fp, (str, Path)):
            name = Path(self.fp).name
        else:
            name = "untitled"

        # Add SPOILER_ prefix if spoiler is True
        if self.spoiler and not name.startswith("SPOILER_"):
            name = f"SPOILER_{name}"

        return name

    def _get_bytes(self) -> bytes:
        """Read and return the whole file content."""
        # Handle path string or Path object
        if isinstance(self.fp, (str, Path)):
            with open(self.fp, "rb") as f:
                return f.read()

        # Handle bytes directly
        elif isinstance(self.fp, bytes):
            return self.fp

        # Handle file-like object (BytesIO, file handle, etc.)
        else:
            # Save current position if seekable
            if hasattr(self.fp, "seek") and hasattr(self.fp, "tell"):
                try:
                    self._original_pos = self.fp.tell()
                    self.fp.seek(0)
                except (OSError, IOError):
                    # Not seekable, continue anyway
                    pass

            data = self.fp.read()

            # Restore position if we saved it
            if self._original_pos is not None:
                try:
                    self.fp.seek(self._original_pos)
                except (OSError, IOError):
                    pass

            return data

    def to_dict(self) -> dict[str, Any]:
        """Build the upload entry the HTTP client sends for this file.

        Reads the content on the first call and reuses it afterwards.

        Returns:
            A dict with ``data`` (the bytes) and ``filename`` keys, plus
            ``description`` when one is set.
        """
        if self._data is None:
            self._data = self._get_bytes()
        payload: dict[str, Any] = {"data": self._data, "filename": self.filename}
        if self.description is not None:
            payload["description"] = self.description
        return payload

    def close(self) -> None:
        """Close the file handle if this `File` opened it itself.

        File-like objects you pass in are never closed for you; close them yourself.
        """
        if self._closer:
            self._closer.close()

    def __enter__(self) -> File:
        """Return this file, for use in a `with` block that calls `close()` on exit."""
        return self

    def __exit__(self, *args: Any) -> None:
        """Call `close()` when leaving the `with` block.

        Args:
            *args: The exception details passed by the `with` statement; ignored.
        """
        self.close()

    def __repr__(self) -> str:
        """Return a debug representation showing the upload filename."""
        return f"<File filename={self.filename!r}>"


__all__ = ("File",)
