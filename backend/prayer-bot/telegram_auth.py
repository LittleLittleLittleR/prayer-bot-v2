"""Checks that a request really comes from a Telegram user of this bot.

Telegram signs the user details ("initData") it gives to a Mini App. See
https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""

import hashlib
import hmac
import json
import os
import time
from dataclasses import dataclass
from typing import Annotated
from urllib.parse import parse_qsl

from fastapi import Depends, Header, HTTPException

MAX_AGE_SECONDS = 24 * 60 * 60
CLOCK_SKEW_SECONDS = 60


@dataclass
class TelegramUser:
    id: int
    name: str
    username: str | None  # without the "@"; not everyone has one
    signed_in_at: int  # when Telegram signed these details, in Unix seconds


def read_user(init_data: str, bot_token: str) -> TelegramUser:
    """Return the Telegram user, or raise ValueError if initData is not valid."""
    fields = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = fields.pop("hash", "")
    check_string = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hash.encode(), received_hash.encode()):
        raise ValueError("signature does not match")

    signed_in_at = int(fields.get("auth_date", "0"))
    age = time.time() - signed_in_at
    if not -CLOCK_SKEW_SECONDS <= age <= MAX_AGE_SECONDS:
        raise ValueError("sign-in has expired")
    if "user" not in fields:
        raise ValueError("no user in sign-in")
    user = json.loads(fields["user"])
    return TelegramUser(
        id=int(user["id"]),
        name=str(user.get("first_name", "")),
        username=user.get("username"),
        signed_in_at=signed_in_at,
    )


def current_user(authorization: Annotated[str, Header()] = "") -> TelegramUser:
    """FastAPI dependency: the signed-in user, from an "Authorization: tma <initData>" header."""
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not bot_token:
        # Without a token anyone could forge a signature, so refuse everything.
        raise HTTPException(503, "TELEGRAM_BOT_TOKEN is not set on the server.")
    scheme, _, init_data = authorization.partition(" ")
    try:
        if scheme != "tma":
            raise ValueError("missing sign-in")
        return read_user(init_data, bot_token)
    except (ValueError, KeyError, TypeError):
        raise HTTPException(401, "Please reopen the app from Telegram.") from None


# The type of a route's "user" parameter. It lets only signed-in users in.
User = Annotated[TelegramUser, Depends(current_user)]
