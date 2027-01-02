"""Sends messages from the bot to its users."""

import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

API_URL = "https://api.telegram.org"
TIMEOUT_SECONDS = 5
FILE_TIMEOUT_SECONDS = 20
# Telegram refuses more than about 30 messages a second. Each sender waits after each
# message, so one update stays below that.
SENDERS = 8
PAUSE_SECONDS = 0.3

# A file name, its type and its content.
File = tuple[str, str, bytes]

logger = logging.getLogger(__name__)


def call_telegram(
    method: str, files: dict[str, File] | None = None, **params
) -> bool | None:
    """Call a Telegram bot method, such as sendMessage, and return whether it worked.

    None means that Telegram gave no clear answer, so it may have worked.

    It never raises, because Telegram also refuses ordinary things, such as messages to
    people who blocked the bot. See https://core.telegram.org/bots/api
    """
    if files:
        body, content_type = build_form(params, files)
        timeout = FILE_TIMEOUT_SECONDS
    else:
        body, content_type = json.dumps(params).encode(), "application/json"
        timeout = TIMEOUT_SECONDS
    request = Request(
        f"{API_URL}/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{method}",
        data=body,
        headers={"Content-Type": content_type},
    )
    try:
        with urlopen(request, timeout=timeout):
            return True
    except (OSError, HTTPException) as error:
        # Never log the error itself or the address, which contains the bot token.
        logger.warning(
            "Telegram %s failed: %s %s",
            method,
            type(error).__name__,
            getattr(error, "code", ""),
        )
        if isinstance(error, HTTPError) and error.code >= 500:
            return None
        # Other URLErrors mean that Telegram refused, or that it was never reached.
        return False if isinstance(error, URLError) else None


def build_form(params: dict, files: dict[str, File]) -> tuple[bytes, str]:
    """Return the body and type of a form with files, which JSON can't carry."""
    boundary = uuid4().hex
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'
        f"{value}\r\n".encode()
        for name, value in params.items()
    ]
    for field, (name, content_type, content) in files.items():
        head = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{field}";'
            f' filename="{name}"\r\nContent-Type: {content_type}\r\n\r\n'
        )
        parts.append(head.encode() + content + b"\r\n")
    body = b"".join(parts) + f"--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def notify_requester(user_id: int, new_prayers: int, told_before: bool) -> None:
    """Tell a requester how many people prayed since the last message."""
    more = "more " if told_before else ""
    people = "person" if new_prayers == 1 else "people"
    text = f"{new_prayers} {more}{people} prayed for you!"
    call_telegram("sendMessage", chat_id=user_id, text=text)


def notify_followers(user_ids: list[int], text: str) -> None:
    """Send the same message to each of these people, SENDERS at a time."""

    def send(user_id: int) -> None:
        call_telegram(
            "sendMessage",
            chat_id=user_id,
            text=text,
            link_preview_options={"is_disabled": True},
        )
        sleep(PAUSE_SECONDS)

    with ThreadPoolExecutor(SENDERS) as pool:
        pool.map(send, user_ids)
