"""Agora AccessToken2 ("007") builder for combined RTC + RTM tokens.

A compact port of the MIT-licensed reference implementation in AgoraIO/Tools
(DynamicKey/AgoraDynamicKey/python3/src/AccessToken2.py). Only the RTC and RTM
services are implemented because that is all ClassAct issues.
"""

import base64
import hmac
import secrets
import struct
import time
import zlib
from dataclasses import dataclass, field
from hashlib import sha256

VERSION = "007"

SERVICE_RTC = 1
SERVICE_RTM = 2

PRIV_RTC_JOIN = 1
PRIV_RTC_PUBLISH_AUDIO = 2
PRIV_RTC_PUBLISH_VIDEO = 3
PRIV_RTC_PUBLISH_DATA = 4
PRIV_RTM_LOGIN = 1


def _u16(x: int) -> bytes:
    return struct.pack("<H", x)


def _u32(x: int) -> bytes:
    return struct.pack("<I", x)


def _str(b: bytes) -> bytes:
    return _u16(len(b)) + b


def _map_u32(m: dict[int, int]) -> bytes:
    out = _u16(len(m))
    for k in sorted(m):
        out += _u16(k) + _u32(m[k])
    return out


@dataclass
class _Service:
    type: int
    privileges: dict[int, int] = field(default_factory=dict)
    tail: bytes = b""

    def pack(self) -> bytes:
        return _u16(self.type) + _map_u32(self.privileges) + self.tail


def _is_hex32(s: str) -> bool:
    if len(s) != 32:
        return False
    try:
        bytes.fromhex(s)
    except ValueError:
        return False
    return True


def build_rtc_rtm_token(
    app_id: str,
    app_certificate: str,
    channel: str,
    uid: int | str,
    ttl_s: int,
    *,
    issue_ts: int | None = None,
    salt: int | None = None,
) -> str:
    """Token granting join + publish in `channel` for `uid`, and RTM login as str(uid)."""
    if not _is_hex32(app_id) or not _is_hex32(app_certificate):
        raise ValueError("app_id and app_certificate must be 32 hex characters")
    if not channel:
        raise ValueError("channel is required")

    issue_ts = issue_ts if issue_ts is not None else int(time.time())
    salt = salt if salt is not None else secrets.SystemRandom().randint(1, 99_999_999)
    uid_bytes = b"" if uid in (0, "0", "") else str(uid).encode()

    rtc = _Service(
        SERVICE_RTC,
        {
            PRIV_RTC_JOIN: ttl_s,
            PRIV_RTC_PUBLISH_AUDIO: ttl_s,
            PRIV_RTC_PUBLISH_VIDEO: ttl_s,
            PRIV_RTC_PUBLISH_DATA: ttl_s,
        },
        _str(channel.encode()) + _str(uid_bytes),
    )
    rtm = _Service(SERVICE_RTM, {PRIV_RTM_LOGIN: ttl_s}, _str(str(uid).encode()))
    services = sorted([rtc, rtm], key=lambda s: s.type)

    signing_info = (
        _str(app_id.encode()) + _u32(issue_ts) + _u32(ttl_s) + _u32(salt) + _u16(len(services))
    )
    for s in services:
        signing_info += s.pack()

    key = hmac.new(_u32(issue_ts), app_certificate.encode(), sha256).digest()
    key = hmac.new(_u32(salt), key, sha256).digest()
    signature = hmac.new(key, signing_info, sha256).digest()
    return VERSION + base64.b64encode(zlib.compress(_str(signature) + signing_info)).decode()
