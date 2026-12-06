"""Video session access.

LiveKit is a media server: people join a *room* and publish audio/video *tracks*.
They prove they are allowed in with a short-lived signed *access token*, which only
our backend can create because it holds the API secret. The browser never sees the
secret, only a token scoped to one room.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Protocol

from livekit import api

TOKEN_TTL = timedelta(minutes=15)


def room_name(application_id: str) -> str:
    return f"lw-{application_id}"


def participant_identity(application_id: str) -> str:
    return f"applicant-{application_id}"


class VideoTokenIssuer(Protocol):
    server_url: str

    def issue(self, room: str, identity: str, ttl: timedelta) -> str: ...


class LiveKitTokenIssuer:
    def __init__(self, server_url: str, api_key: str, api_secret: str) -> None:
        self.server_url = server_url
        self._api_key = api_key
        self._api_secret = api_secret

    def issue(self, room: str, identity: str, ttl: timedelta) -> str:
        # Least privilege: join this one room, send audio/video, receive tracks.
        # No data channel, no admin, no other rooms.
        grants = api.VideoGrants(
            room_join=True,
            room=room,
            can_publish=True,
            can_subscribe=True,
            can_publish_data=False,
        )
        token = (
            api.AccessToken(self._api_key, self._api_secret)
            .with_identity(identity)
            .with_ttl(ttl)
            .with_grants(grants)
        )
        return token.to_jwt()
