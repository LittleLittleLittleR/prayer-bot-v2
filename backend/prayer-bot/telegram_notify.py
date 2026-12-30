"""Sends messages from the bot to its users."""

import json
import logging
import os
from http.client import HTTPException
from urllib.request import Request, urlopen

API_URL = "https://api.telegram.org"
TIMEOUT_SECONDS = 5

logger = logging.getLogger(__name__)


def notify_requester(user_id: int, new_prayers: int, told_before: bool) -> None:
    """Tell a requester how many people prayed since the last message. It never raises, because the prayer is
    already saved, and Telegram refuses messages to people who blocked the bot.
    """
    more = "more " if told_before else ""
    people = "person" if new_prayers == 1 else "people"
    text = f"{new_prayers} {more}{people} prayed for you!"
    request = Request(
        f"{API_URL}/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage",
        data=json.dumps({"chat_id": user_id, "text": text}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS):
            pass
    except (OSError, HTTPException) as error:
        # Never log the error itself or the address, which contains the bot token.
        logger.warning(
            "Prayer notification not sent: %s %s",
            type(error).__name__,
            getattr(error, "code", ""),
        )
