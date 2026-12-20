"""Player protocol for Secure Audio FE-P."""

from __future__ import annotations

import asyncio
import contextlib
from typing import TYPE_CHECKING

import aiohttp
from music_assistant_models.enums import ContentType, PlaybackState, PlayerFeature, ProtocolRole

from music_assistant.constants import PlaybackMethod
from music_assistant.models.player import PlayerMedia
from music_assistant.models.player_protocol import Delivery, PlayableFormat, PlayerProtocol

if TYPE_CHECKING:
    from .provider import SecureAudioProvider


class SecureAudioPlayer(PlayerProtocol):
    """One fixed gateway target exposed as a Music Assistant player."""

    _attr_role = ProtocolRole.NATIVE

    def __init__(
        self,
        provider: SecureAudioProvider,
        protocol_id: str,
        target: str,
        name: str,
    ) -> None:
        """Initialize one fixed player target."""
        super().__init__(provider, protocol_id)
        self.target = target
        self._attr_name = name
        self._attr_supported_features = {PlayerFeature.PLAY_MEDIA}
        self._attr_playback_state = PlaybackState.IDLE
        self._relay_task: asyncio.Task[None] | None = None

    @property
    def playback_methods(self) -> set[PlaybackMethod]:
        """Offer only the continuous stream playback method."""
        return {PlaybackMethod.CONTINUOUS}

    @property
    def playable_formats(self) -> list[PlayableFormat]:
        """Prefer an uncompressed stream that the gateway can transcode for the target."""
        return [
            PlayableFormat(
                ContentType.WAV,
                (44100, 48000),
                (16,),
                (Delivery.STREAM,),
            )
        ]

    @property
    def declares_supported_sample_rates(self) -> bool:
        """Declare the exact formats above."""
        return True

    async def on_detach(self) -> None:
        """Stop target activity when Music Assistant detaches this protocol."""
        await self._stop_target()
        await super().on_detach()

    async def play(self) -> None:
        """Keep an already-running continuous stream playing."""
        if self._relay_task is None or self._relay_task.done():
            return
        self._attr_playback_state = PlaybackState.PLAYING
        self.update_state()

    async def stop(self) -> None:
        """Stop the relay and clear the gateway target."""
        await self._stop_target()

    async def play_media(self, media: PlayerMedia) -> None:
        """Resolve and relay a Music Assistant continuous stream."""
        await self._cancel_relay()
        with contextlib.suppress(aiohttp.ClientError, asyncio.TimeoutError):
            await self.provider.gateway_stop(self.target)

        source_url = await self.provider.mass.streams.resolve_stream_url(
            self.protocol_id, media
        )
        self._attr_current_media = media
        self._attr_active_source = self.protocol_id
        self._attr_playback_state = PlaybackState.PLAYING
        self.update_state()

        self._relay_task = asyncio.create_task(
            self._run_relay(source_url),
            name=f"sec-audio-fep-{self.target}",
        )

    async def _stop_target(self) -> None:
        """Cancel the relay and best-effort stop the fixed gateway target."""
        await self._cancel_relay()
        with contextlib.suppress(aiohttp.ClientError, asyncio.TimeoutError):
            await self.provider.gateway_stop(self.target)
        self._set_idle()

    async def _run_relay(self, source_url: str) -> None:
        try:
            await self.provider.relay(self.target, source_url)
        except asyncio.CancelledError:
            raise
        except Exception:
            self.provider.logger.exception("Audio relay failed for %s", self.display_name)
        finally:
            if self._relay_task is asyncio.current_task():
                self._relay_task = None
                self._set_idle()

    async def _cancel_relay(self) -> None:
        task = self._relay_task
        self._relay_task = None
        if task is None:
            return
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    def _set_idle(self) -> None:
        self._attr_playback_state = PlaybackState.IDLE
        self._attr_active_source = None
        self._attr_current_media = None
        self.update_state()
