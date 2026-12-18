"""Voice connections over LiveKit and FFmpeg audio playback.

Importing this module needs the `voice` extra (`pip install fluxer.py[voice]`);
without it the import raises `ImportError`.
"""

from __future__ import annotations

# pyright: reportMissingImports=false

import asyncio
import logging
import shlex
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:
    from .gateway import Gateway

log = logging.getLogger(__name__)

try:
    import livekit.rtc as rtc
except ImportError:
    raise ImportError(
        "Voice support requires the 'voice' extra: pip install fluxer.py[voice]"
    ) from None


class FFmpegPCMAudio:
    """An audio source that decodes a file or URL to PCM with FFmpeg.

    Pass it to `VoiceClient.play()`. FFmpeg runs only while the source plays,
    converting the input to signed 16-bit PCM at `sample_rate`.

    Note:
        Requires the `voice` extra: `pip install fluxer.py[voice]` and an
        `ffmpeg` executable.

    Attributes:
        path: The input FFmpeg reads, a file path or any input FFmpeg accepts
            (such as a URL).
        executable: The FFmpeg executable name or path.
        before_options: Extra FFmpeg arguments placed before `-i`, or `None`.
        options: Extra FFmpeg arguments placed after the input, or `None`.
        sample_rate: The output sample rate in Hz.
        num_channels: The number of output audio channels.
    """

    def __init__(
        self,
        path: str,
        *,
        executable: str = "ffmpeg",
        before_options: str | None = None,
        options: str | None = None,
        sample_rate: int = 48000,
        num_channels: int = 2,
    ) -> None:
        """Create an FFmpeg audio source.

        Args:
            path: The input for FFmpeg to read, a file path or URL.
            executable: The FFmpeg executable name or path.
            before_options: Extra FFmpeg arguments placed before `-i`, as one
                shell-style string (for example `"-ss 30"`).
            options: Extra FFmpeg arguments placed after the input, as one
                shell-style string.
            sample_rate: The output sample rate in Hz.
            num_channels: The number of output audio channels.

        Note:
            Requires the `voice` extra: `pip install fluxer.py[voice]`.
        """
        self.path: str = path
        self.executable: str = executable
        self.before_options: str | None = before_options
        self.options: str | None = options
        self.sample_rate: int = sample_rate
        self.num_channels: int = num_channels


class VoiceClient:
    """A voice connection to a guild voice channel, carried over LiveKit.

    You get one from `Client.join_voice()` or `Channel.connect()`; don't create
    it yourself. It plays one audio source at a time. Use it as an async
    context manager to disconnect automatically.

    Note:
        Requires the `voice` extra: `pip install fluxer.py[voice]`.
    """

    def __init__(self, guild_id: int, channel_id: int, gateway: Gateway) -> None:
        """Create a voice client for a channel; `Client.join_voice()` does this.

        Args:
            guild_id: The ID of the guild the voice channel is in.
            channel_id: The ID of the voice channel.
            gateway: The gateway session that serves the guild, used to send
                voice state updates.

        Note:
            Requires the `voice` extra: `pip install fluxer.py[voice]`.
        """
        self._guild_id = guild_id
        self._channel_id = channel_id
        self._gateway = gateway
        self._connection_id: str | None = None
        self._failure: Exception | None = None
        self._placement = asyncio.Event()
        self._room: rtc.Room | None = None
        self._connected = asyncio.Event()
        self._current_track: rtc.LocalAudioTrack | None = None
        self._current_publication: rtc.LocalTrackPublication | None = None
        self._resume_event = asyncio.Event()
        self._resume_event.set()
        self._playback_task: asyncio.Task[None] | None = None

    @property
    def is_connected(self) -> bool:
        """Whether the LiveKit room is connected."""
        return self._room is not None and self._connected.is_set()

    @property
    def is_playing(self) -> bool:
        """Whether an audio track is published, including while it is paused."""
        return self._current_publication is not None

    @property
    def is_paused(self) -> bool:
        """Whether playback is paused with `pause()` while a track is published."""
        return self._current_publication is not None and not self._resume_event.is_set()

    @property
    def channel_id(self) -> int:
        """The ID of the voice channel this client joined."""
        return self._channel_id

    @property
    def guild_id(self) -> int:
        """The ID of the guild the voice channel is in."""
        return self._guild_id

    def pause(self) -> None:
        """Pause the current `FFmpegPCMAudio` playback.

        FFmpeg output stops being read until `resume()`; the track stays
        published. A raw LiveKit `AudioSource` isn't affected, since you feed it
        yourself.
        """
        self._resume_event.clear()

    def resume(self) -> None:
        """Resume playback paused with `pause()`."""
        self._resume_event.set()

    async def _wait_until_connected(self, timeout: float = 30.0) -> None:
        await asyncio.wait_for(self._placement.wait(), timeout=timeout)
        if self._failure is not None:
            raise self._failure

    async def _on_voice_server_update(
        self,
        endpoint: str,
        token: str,
        connection_id: str,
    ) -> None:
        """Connect with the issued grant and remember its connection identity."""
        self._connection_id = connection_id
        self._connected.clear()
        if self._room is not None:
            await self.stop()
            await self._room.disconnect()
        room = rtc.Room()
        self._room = room

        def disconnected(*args: Any) -> None:
            if self._room is room:
                self._connected.clear()

        room.on("disconnected", disconnected)
        try:
            await room.connect(endpoint, token)
        except Exception as exc:
            self._failure = exc
            await room.disconnect()
            self._room = None
        else:
            self._connected.set()
        finally:
            self._placement.set()

    def _reject_placement(self, message: str) -> None:
        self._failure = RuntimeError(message)
        self._placement.set()

    async def _publish_track(self, source: rtc.AudioSource) -> None:
        if self._room is None:
            raise RuntimeError("Cannot play audio before connecting to a voice channel")

        track = rtc.LocalAudioTrack.create_audio_track("audio", source)
        options = rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE)

        self._current_publication = await self._room.local_participant.publish_track(
            track, options
        )
        self._current_track = track

    async def play(
        self,
        source: FFmpegPCMAudio | rtc.AudioSource,
        *,
        after: Callable[[Exception | None], Any] | None = None,
    ) -> None:
        """Start playing an audio source, stopping whatever is playing first.

        An `FFmpegPCMAudio` plays in the background, so this returns as soon as
        playback starts; use `play_file()` to wait for the end. A LiveKit
        `AudioSource` is published as a track that you feed frames into
        yourself.

        Args:
            source: An `FFmpegPCMAudio`, or a `livekit.rtc.AudioSource`.
            after: For an `FFmpegPCMAudio` only: a function (or coroutine
                function) called when playback ends, with the exception that
                stopped it or `None`. Errors it raises are logged.

        Raises:
            TypeError: `after` was given with a LiveKit `AudioSource`.
            RuntimeError: The client isn't connected to a voice channel (for a
                LiveKit `AudioSource`; an `FFmpegPCMAudio` passes the error to
                `after`).

        Note:
            Requires the `voice` extra: `pip install fluxer.py[voice]`.
        """
        await self.stop()
        if isinstance(source, FFmpegPCMAudio):
            self._playback_task = asyncio.get_running_loop().create_task(
                self._run_ffmpeg(source, after)
            )
        else:
            if after is not None:
                raise TypeError("after= is not supported for a raw AudioSource")
            await self._publish_track(source)

    async def _run_ffmpeg(
        self,
        source: FFmpegPCMAudio,
        after: Callable[[Exception | None], Any] | None,
    ) -> None:
        error: Exception | None = None
        try:
            await self._run_ffmpeg_loop(source)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            error = e
            log.exception("ffmpeg playback error")
        finally:
            self._resume_event.set()
            if self._room is not None and self._current_publication is not None:
                try:
                    await self._room.local_participant.unpublish_track(
                        self._current_publication.sid
                    )
                except Exception:
                    pass
            self._current_track = None
            self._current_publication = None
            self._playback_task = None
            if after:
                try:
                    result = after(error)
                    if asyncio.iscoroutine(result):
                        await result
                except Exception:
                    log.exception("Exception in audio 'after' callback")

    async def _run_ffmpeg_loop(self, source: FFmpegPCMAudio) -> None:
        if self._room is None:
            raise RuntimeError("Cannot play audio before connecting to a voice channel")

        # 20ms Opus frames at 48kHz = 960 samples; s16le = 2 bytes/sample
        chunk_bytes = 960 * source.num_channels * 2

        # Keep ffmpeg process handling predictable for background playback.
        args = [source.executable]
        if source.before_options:
            args += shlex.split(source.before_options)
        args += [
            "-i",
            source.path,
            "-vn",
            "-f",
            "s16le",
            "-ar",
            str(source.sample_rate),
            "-ac",
            str(source.num_channels),
            "-loglevel",
            "warning",
        ]
        if source.options:
            args += shlex.split(source.options)
        args.append("pipe:1")

        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )

        if proc.stdout is None:
            raise RuntimeError("ffmpeg did not open stdout")

        rtc_source = rtc.AudioSource(source.sample_rate, source.num_channels)
        await self._publish_track(rtc_source)

        try:
            while True:
                await self._resume_event.wait()
                data = await proc.stdout.read(chunk_bytes)
                if not data:
                    break

                if len(data) < chunk_bytes:  # pad final chunk with silence
                    data = data + b"\x00" * (chunk_bytes - len(data))
                n_samples = len(data) // (2 * source.num_channels)
                frame = rtc.AudioFrame(
                    data=data,
                    sample_rate=source.sample_rate,
                    num_channels=source.num_channels,
                    samples_per_channel=n_samples,
                )
                await rtc_source.capture_frame(frame)
                await asyncio.sleep(n_samples / source.sample_rate)
        finally:
            if proc.returncode is None:
                proc.kill()
            await proc.wait()

    async def stop(self) -> None:
        """Stop playback and unpublish the audio track.

        For an `FFmpegPCMAudio`, the FFmpeg process is killed and `after` is
        called with `None`. Does nothing when nothing is playing.

        Note:
            Requires the `voice` extra: `pip install fluxer.py[voice]`.
        """
        if self._playback_task is not None and not self._playback_task.done():
            self._playback_task.cancel()
            try:
                await self._playback_task
            except (asyncio.CancelledError, Exception):
                pass
            return

        self._resume_event.set()
        if self._room is not None and self._current_publication is not None:
            await self._room.local_participant.unpublish_track(
                self._current_publication.sid
            )
        self._current_track = None
        self._current_publication = None

    async def play_file(
        self,
        path: str,
        *,
        after: Callable[[Exception | None], Any] | None = None,
    ) -> None:
        """Play a file with FFmpeg and wait until it finishes.

        Same as `play(FFmpegPCMAudio(path), after=after)`, but returns only when
        playback ends or is stopped.

        Args:
            path: The file path or URL for FFmpeg to read.
            after: A function (or coroutine function) called when playback ends,
                with the exception that stopped it or `None`.

        Note:
            Requires the `voice` extra: `pip install fluxer.py[voice]`.
        """
        await self.play(
            FFmpegPCMAudio(path),
            after=after,
        )
        if self._playback_task is not None:
            await self._playback_task

    async def disconnect(self) -> None:
        """Stop playback, leave the voice channel and close the LiveKit room.

        Sends a voice state update that drops this connection when the gateway
        is connected. Calling it again is safe.

        Note:
            Requires the `voice` extra: `pip install fluxer.py[voice]`.
        """
        await self.stop()
        try:
            if self._connection_id is not None and self._gateway.is_connected:
                await self._gateway.update_voice_state(
                    guild_id=str(self._guild_id),
                    channel_id=None,
                    connection_id=self._connection_id,
                )
        finally:
            if self._room is not None:
                await self._room.disconnect()
                self._room = None
            self._connected.clear()
            self._connection_id = None

    async def __aenter__(self) -> VoiceClient:
        """Enter the context.

        Returns:
            This voice client.
        """
        return self

    async def __aexit__(self, *_: object) -> None:
        """Disconnect when leaving the context.

        Args:
            *_: The exception details, ignored.
        """
        await self.disconnect()


__all__ = ("FFmpegPCMAudio", "VoiceClient")
