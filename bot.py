from __future__ import annotations

import asyncio
import os
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlsplit

from aiogram import Bot, Dispatcher, F
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.exceptions import TelegramNetworkError
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from aiogram.utils.backoff import BackoffConfig
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent

# Always load the .env file beside this bot.py and override stale values
# inherited from Windows or the IDE.
load_dotenv(BASE_DIR / ".env", override=True)
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()


def resolve_telegram_proxy() -> tuple[str | None, str | None]:
    """Use the explicit bot proxy first, then standard proxy environment variables."""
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
    """Describe a proxy without revealing embedded usernames or passwords."""
    try:
        parts = urlsplit(proxy_url)
        host = parts.hostname or "unknown-host"
        port = f":{parts.port}" if parts.port else ""
        scheme = parts.scheme or "proxy"
        return f"{scheme}://{host}{port}"
    except ValueError:
        return "configured (URL could not be parsed)"


TELEGRAM_PROXY, TELEGRAM_PROXY_SOURCE = resolve_telegram_proxy()
POLLING_BACKOFF = BackoffConfig(
    min_delay=2.0,
    max_delay=30.0,
    factor=1.6,
    jitter=0.2,
)


class OrderForm(StatesGroup):
    amount = State()
    order_number = State()
    date_time = State()
    manual_date_time = State()


def date_choice_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📅 Подставить текущие дату и время",
                    callback_data="dt:now",
                )
            ],
            [
                InlineKeyboardButton(
                    text="✍️ Ввести дату и время вручную",
                    callback_data="dt:manual",
                )
            ],
            [InlineKeyboardButton(text="Отмена", callback_data="dt:cancel")],
        ]
    )


def parse_amount(raw: str) -> Decimal | None:
    cleaned = (
        raw.strip()
        .replace("₽", "")
        .replace("руб.", "")
        .replace("руб", "")
        .replace(" ", "")
        .replace(",", ".")
    )
    try:
        amount = Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None

    if not amount.is_finite() or amount <= 0 or amount > Decimal("999999999"):
        return None

    return amount.quantize(Decimal("0.01"))


def format_money(amount: Decimal) -> str:
    return f"{amount:,.2f}".replace(",", " ").replace(".", ",") + " ₽"


def validate_order_number(raw: str) -> str | None:
    value = raw.strip()
    if not value or len(value) > 40:
        return None
    if not re.fullmatch(r"[\wА-Яа-яЁё№/#.-]+", value, flags=re.UNICODE):
        return None
    return value


def parse_datetime(raw: str) -> datetime | None:
    value = raw.strip()
    formats = (
        "%d.%m.%Y %H:%M",
        "%d.%m.%y %H:%M",
        "%d.%m.%Y %H.%M",
    )
    for date_format in formats:
        try:
            return datetime.strptime(value, date_format)
        except ValueError:
            continue
    return None


async def clear_state(state: FSMContext) -> None:
    await state.clear()


async def ask_amount(message: Message, state: FSMContext) -> None:
    await state.set_state(OrderForm.amount)
    await message.answer(
        "Введи сумму заказа, например: 306 или 306,50"
    )


async def begin_creation(message: Message, state: FSMContext) -> None:
    await clear_state(state)
    await ask_amount(message, state)


def build_order_summary(
    amount: Decimal,
    order_number: str,
    order_datetime: datetime,
) -> str:
    """Build a plain-text order summary, not a payment or fiscal receipt."""
    return (
        "🧾 СВОДКА ЗАКАЗА\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Номер заказа: {order_number}\n"
        f"Дата: {order_datetime.strftime('%d.%m.%Y')}\n"
        f"Время: {order_datetime.strftime('%H:%M')}\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"Сумма заказа: {format_money(amount)}\n"
        "Статус оплаты: не проверяется ботом\n\n"
        "Это информационная сводка заказа, а не кассовый чек "
        "и не подтверждение платежа."
    )


async def main() -> None:
    if not BOT_TOKEN or BOT_TOKEN == "PASTE_YOUR_BOT_TOKEN_HERE":
        raise RuntimeError(
            "Не найден рабочий BOT_TOKEN. Заполни .env рядом с bot.py: "
            "BOT_TOKEN=токен_от_BotFather"
        )

    if TELEGRAM_PROXY:
        print(
            f"Telegram proxy: {safe_proxy_label(TELEGRAM_PROXY)} "
            f"(source: {TELEGRAM_PROXY_SOURCE})"
        )
    else:
        print(
            "Telegram proxy: not configured; using the Windows/HAPP-Xray "
            "network route directly."
        )
        print(
            "If getMe works but getUpdates disconnects, set TELEGRAM_PROXY "
            "to the local HTTP or SOCKS5 listener shown in HAPP-Xray."
        )

    session = AiohttpSession(proxy=TELEGRAM_PROXY, timeout=90)
    bot = Bot(token=BOT_TOKEN, session=session)
    dp = Dispatcher()

    try:
        me = None
        for attempt in range(1, 6):
            try:
                me = await bot.get_me()
                break
            except TelegramNetworkError as exc:
                if attempt == 5:
                    print(
                        "Could not connect to Telegram after 5 attempts: "
                        f"{type(exc).__name__}: {exc}"
                    )
                    raise
                delay = min(2 ** (attempt - 1), 12)
                print(
                    f"Telegram connection attempt {attempt}/5 failed "
                    f"({type(exc).__name__}: {exc}). Retrying in {delay}s."
                )
                await asyncio.sleep(delay)

        if me is None:
            raise RuntimeError("Telegram getMe did not return bot information.")

        print(f"Telegram connected: @{me.username} (bot id: {me.id})")
        await bot.delete_webhook(drop_pending_updates=False)

        @dp.message(CommandStart())
        async def command_start(message: Message, state: FSMContext) -> None:
            await clear_state(state)
            await message.answer(
                "Привет! Я отправляю текстовую сводку заказа.\n\n"
                "Отправь /create, введи сумму и номер заказа, затем выбери "
                "дату и время. В ответ я пришлю обычное текстовое сообщение.\n\n"
                "Сводка не является кассовым чеком и не подтверждает оплату."
            )

        @dp.message(Command("create"))
        async def command_create(message: Message, state: FSMContext) -> None:
            await begin_creation(message, state)

        @dp.message(Command("cancel"))
        async def command_cancel(message: Message, state: FSMContext) -> None:
            await clear_state(state)
            await message.answer(
                "Создание сводки отменено. Для новой отправь /create."
            )

        @dp.message(OrderForm.amount)
        async def receive_amount_message(
            message: Message,
            state: FSMContext,
        ) -> None:
            amount = parse_amount(message.text or "")
            if amount is None:
                await message.answer(
                    "Не понял сумму. Введи положительное число, например 1250,00."
                )
                return

            await state.update_data(amount=str(amount))
            await state.set_state(OrderForm.order_number)
            await message.answer("Теперь введи номер заказа (до 40 символов).")

        @dp.message(OrderForm.order_number)
        async def receive_order_number_message(
            message: Message,
            state: FSMContext,
        ) -> None:
            order_number = validate_order_number(message.text or "")
            if order_number is None:
                await message.answer(
                    "Номер слишком длинный или содержит недопустимые символы. "
                    "Попробуй ещё раз."
                )
                return

            await state.update_data(order_number=order_number)
            await state.set_state(OrderForm.date_time)
            await message.answer(
                "Как указать дату и время?",
                reply_markup=date_choice_keyboard(),
            )

        async def send_order_summary(
            target_message: Message,
            state: FSMContext,
            order_datetime: datetime,
        ) -> None:
            data = await state.get_data()
            amount = Decimal(data["amount"])
            order_number = data["order_number"]
            await state.clear()

            summary = build_order_summary(
                amount=amount,
                order_number=order_number,
                order_datetime=order_datetime,
            )
            await target_message.answer(summary)
            await target_message.answer(
                "Готово. Для следующей сводки отправь /create."
            )

        @dp.callback_query(
            OrderForm.date_time,
            F.data.startswith("dt:"),
        )
        async def date_time_choice(
            callback: CallbackQuery,
            state: FSMContext,
        ) -> None:
            choice = (callback.data or "").split(":", 1)[1]
            await callback.answer()

            if choice == "cancel":
                await clear_state(state)
                if callback.message:
                    await callback.message.edit_text(
                        "Создание сводки отменено. Для новой отправь /create."
                    )
                return

            if choice == "now":
                if callback.message:
                    await send_order_summary(
                        callback.message,
                        state,
                        datetime.now(),
                    )
                return

            if choice == "manual":
                await state.set_state(OrderForm.manual_date_time)
                if callback.message:
                    await callback.message.edit_text(
                        "Введи дату и время в формате ДД.ММ.ГГГГ ЧЧ:ММ\n"
                        "Например: 21.12.2026 14:35"
                    )

        @dp.message(OrderForm.manual_date_time)
        async def receive_manual_datetime(
            message: Message,
            state: FSMContext,
        ) -> None:
            value = parse_datetime(message.text or "")
            if value is None:
                await message.answer(
                    "Формат не распознан. Пример: 21.12.2026 14:35."
                )
                return

            await send_order_summary(message, state, value)

        @dp.message()
        async def fallback(message: Message) -> None:
            await message.answer(
                "Для создания текстовой сводки отправь /create. Для отмены — /cancel."
            )

        print("Bot polling started. Press Ctrl+C to stop.")
        await dp.start_polling(
            bot,
            polling_timeout=15,
            backoff_config=POLLING_BACKOFF,
            allowed_updates=dp.resolve_used_update_types(),
        )

    finally:
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Bot stopped by user.")
