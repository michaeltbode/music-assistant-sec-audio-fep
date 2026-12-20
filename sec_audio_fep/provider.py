"""Provider implementation for Secure Audio FE-P."""

from __future__ import annotations

import asyncio
import contextlib
import re
import ssl
from typing import cast
from urllib.parse import urlsplit

import aiohttp
from music_assistant_models.config_entries import ConfigEntry
from music_assistant_models.enums import ConfigEntryType

from music_assistant.models.player_provider import PlayerProvider

from .constants import (
    CONF_CA_PATH,
    CONF_CLIENT_CERT_PATH,
    CONF_CLIENT_KEY_PATH,
    CONF_GATEWAY_URL,
    CONF_PLAYERS,
    DEFAULT_CA_PATH,
    DEFAULT_CLIENT_CERT_PATH,
    DEFAULT_CLIENT_KEY_PATH,
    DEFAULT_GATEWAY_URL,
    DEFAULT_PLAYERS,
)
from .player import SecureAudioPlayer

_TARGET_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class SecureAudioProvider(PlayerProvider):
    """Relay Music Assistant audio to a mutually authenticated HTTPS gateway."""

    session: aiohttp.ClientSession
    gateway_url: str

    async def get_config_entries(self) -> tuple[ConfigEntry, ...]:
        """Return provider configuration entries."""
        return (
            ConfigEntry(
                key=CONF_GATEWAY_URL,
                type=ConfigEntryType.STRING,
                label="Gateway URL",
                required=True,
                default_value=DEFAULT_GATEWAY_URL,
                description="HTTPS origin of the secure audio gateway, including its port.",
            ),
            ConfigEntry(
                key=CONF_PLAYERS,
                type=ConfigEntryType.STRING,
                label="Player targets",
                required=True,
                default_value=DEFAULT_PLAYERS,
                description="Comma-separated target:Display Name entries.",
            ),
            ConfigEntry(
                key=CONF_CA_PATH,
                type=ConfigEntryType.STRING,
                label="CA certificate path",
                required=True,
                default_value=DEFAULT_CA_PATH,
            ),
            ConfigEntry(
                key=CONF_CLIENT_CERT_PATH,
                type=ConfigEntryType.STRING,
                label="Client certificate path",
                required=True,
                default_value=DEFAULT_CLIENT_CERT_PATH,
            ),
            ConfigEntry(
                key=CONF_CLIENT_KEY_PATH,
                type=ConfigEntryType.STRING,
                label="Client private-key path",
                required=True,
                default_value=DEFAULT_CLIENT_KEY_PATH,
            ),
        )

    async def handle_async_init(self) -> None:
        """Build the verified TLS client and validate local configuration."""
        self.gateway_url = self._validated_gateway_url(
            cast(str, self.config.get_value(CONF_GATEWAY_URL, DEFAULT_GATEWAY_URL))
        )
        ca_path = cast(str, self.config.get_value(CONF_CA_PATH, DEFAULT_CA_PATH))
        cert_path = cast(
            str, self.config.get_value(CONF_CLIENT_CERT_PATH, DEFAULT_CLIENT_CERT_PATH)
        )
        key_path = cast(
            str, self.config.get_value(CONF_CLIENT_KEY_PATH, DEFAULT_CLIENT_KEY_PATH)
        )

        tls = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=ca_path)
        tls.minimum_version = ssl.TLSVersion.TLSv1_2
        tls.load_cert_chain(certfile=cert_path, keyfile=key_path)

        connector = aiohttp.TCPConnector(ssl=tls, limit=8, limit_per_host=8)
        self.session = aiohttp.ClientSession(
            connector=connector,
            timeout=aiohttp.ClientTimeout(total=None, connect=10, sock_connect=10),
            raise_for_status=True,
        )
        self._players = self._parse_players(
            cast(str, self.config.get_value(CONF_PLAYERS, DEFAULT_PLAYERS))
        )

    async def discover_players(self) -> None:
        """Register every configured fixed target, repeat-safely."""
        for target, name in self._players.items():
            protocol_id = f"{self.instance_id}:{target}"
            if self.get_protocol(protocol_id):
                continue
            await self.mass.players.register(
                SecureAudioPlayer(self, protocol_id, target, name)
            )

    async def unload(self, is_removed: bool = False) -> None:
        """Stop active relays and close the shared HTTP client."""
        for protocol in tuple(self.protocols):
            if isinstance(protocol, SecureAudioPlayer):
                await protocol.shutdown()
        if hasattr(self, "session"):
            await self.session.close()

    async def gateway_stop(self, target: str) -> None:
        """Stop one allowlisted target at the gateway."""
        self._require_target(target)
        async with self.session.post(f"{self.gateway_url}/stop/{target}") as response:
            await response.read()

    async def relay(self, target: str, source_url: str) -> None:
        """Stream one Music Assistant response into one allowlisted gateway target."""
        self._require_target(target)
        async with self.session.get(source_url) as source:
            content_type = source.headers.get("Content-Type", "application/octet-stream")

            async def chunks():
                async for chunk in source.content.iter_chunked(64 * 1024):
                    if chunk:
                        yield chunk

            async with self.session.post(
                f"{self.gateway_url}/play/{target}",
                data=chunks(),
                headers={"Content-Type": content_type},
            ) as response:
                await response.read()

    def _require_target(self, target: str) -> None:
        if target not in self._players:
            raise ValueError("Player target is not allowlisted")

    @staticmethod
    def _validated_gateway_url(value: str) -> str:
        parsed = urlsplit(value.strip())
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or parsed.path not in ("", "/")
        ):
            raise ValueError("Gateway URL must be an HTTPS origin without credentials or a path")
        return value.strip().rstrip("/")

    @staticmethod
    def _parse_players(value: str) -> dict[str, str]:
        players: dict[str, str] = {}
        for raw_entry in value.split(","):
            entry = raw_entry.strip()
            if not entry:
                continue
            target, separator, name = entry.partition(":")
            target = target.strip()
            name = name.strip()
            if not separator or not _TARGET_RE.fullmatch(target) or not name:
                raise ValueError("Players must be comma-separated target:Display Name entries")
            if target in players:
                raise ValueError("Player targets must be unique")
            players[target] = name
        if not players:
            raise ValueError("At least one player target is required")
        return players
