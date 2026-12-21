from __future__ import annotations

import asyncio
import os
from pathlib import Path
from urllib.parse import urlsplit

from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.exceptions import TelegramConflictError, TelegramNetworkError
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()


def resolve_proxy() -> tuple[str | None, str | None]:
    names = (
        "TELEGRAM_PROXY",
        "HTTPS_PROXY",
        "https_proxy",
        "ALL_PROXY",
        "all_proxy",
        "HTTP_PROXY",
        "http_proxy",
    )
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value, name
    return None, None


def safe_proxy_label(proxy_url: str) -> str:
    try:
        parts = urlsplit(proxy_url)
        host = parts.hostname or "unknown-host"
        port = f":{parts.port}" if parts.port else ""
        return f"{parts.scheme or 'proxy'}://{host}{port}"
    except ValueError:
        return "configured (invalid URL)"


async def main() -> int:
    if not BOT_TOKEN:
        print("ERROR: BOT_TOKEN not found in .env")
        return 2

    proxy, source = resolve_proxy()
    if proxy:
        print(f"Proxy: {safe_proxy_label(proxy)} (source: {source})")
    else:
        print("Proxy: not configured; testing direct connection.")

    session = AiohttpSession(proxy=proxy, timeout=30)
    bot = Bot(token=BOT_TOKEN, session=session)

    try:
        print("\n1/2 Checking Telegram getMe...")
        me = await bot.get_me()
        print(f"PASS: Telegram API answered for @{me.username} (id={me.id}).")

        print("\n2/2 Checking getUpdates long polling for 5 seconds...")
        await bot.delete_webhook(drop_pending_updates=False)
        updates = await bot.get_updates(timeout=5, allowed_updates=[])
        print(f"PASS: getUpdates answered. Pending updates: {len(updates)}.")
        print("\nNetwork test completed successfully.")
        return 0

    except TelegramConflictError as exc:
        print("\nCONFLICT: another bot process may already be polling,")
        print("or the bot API is still configured with a webhook.")
        print(f"Details: {exc}")
        return 3

    except TelegramNetworkError as exc:
        print("\nNETWORK ERROR: the aiogram/aiohttp request was disconnected.")
        print(f"Type: {type(exc).__name__}")
        print(f"Details: {exc}")
        print(
            "\nIf PowerShell works but this test fails, configure TELEGRAM_PROXY "
            "in .env using the local HTTP/SOCKS5 proxy URL from HAPP-Xray."
        )
        return 4

    except Exception as exc:
        print(f"UNEXPECTED ERROR: {type(exc).__name__}: {exc}")
        return 5

    finally:
        await bot.session.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
