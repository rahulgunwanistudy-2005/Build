import base64
import struct
import zlib

import pytest

from classact.integrations.agora_token import build_rtc_rtm_token

APP_ID = "970CA35de60c44645bbae8a215061b33"
APP_CERT = "5CFd2fd1755d40ecb72977518be15d3b"

# Produced by Agora's reference AccessToken2.py (AgoraIO/Tools) with the same inputs.
GOLDEN = (
    "007eJxTYLgnojZhg5Lmbd7ed7I1qjdcj68Nz2Lvbz3/ImTWy1MtRScUGCzNDZwdjU1TUs0Mkk1MzExMk5ISUy0SjQxNDcwMk4yNG"
    "T4Gp0YwMTBYGjAwMDEwMrAAMYjPBCaZwSQLmGRlKMrPzzVkYTA0MDAEKWWESoL4ALo6IIk="
)


def test_matches_reference_implementation() -> None:
    token = build_rtc_rtm_token(APP_ID, APP_CERT, "room1", 1001, 600, issue_ts=1_700_000_000, salt=12345)
    assert token == GOLDEN


def test_token_embeds_app_id_and_expiry() -> None:
    token = build_rtc_rtm_token(APP_ID, APP_CERT, "room1", 42, 900, issue_ts=1_700_000_000, salt=1)
    assert token.startswith("007")
    raw = zlib.decompress(base64.b64decode(token[3:]))
    sig_len = struct.unpack("<H", raw[:2])[0]
    info = raw[2 + sig_len :]
    app_len = struct.unpack("<H", info[:2])[0]
    assert info[2 : 2 + app_len].decode() == APP_ID
    issue_ts, ttl = struct.unpack("<II", info[2 + app_len : 10 + app_len])
    assert (issue_ts, ttl) == (1_700_000_000, 900)


@pytest.mark.parametrize(
    ("app_id", "cert", "channel"),
    [("short", APP_CERT, "c"), (APP_ID, "zz" * 16, "c"), (APP_ID, APP_CERT, "")],
)
def test_rejects_bad_inputs(app_id: str, cert: str, channel: str) -> None:
    with pytest.raises(ValueError):
        build_rtc_rtm_token(app_id, cert, channel, 1, 60)
