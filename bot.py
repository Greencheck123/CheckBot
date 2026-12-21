from __future__ import annotations

import asyncio
import os
import re
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from dotenv import load_dotenv
from PIL import Image, ImageOps, UnidentifiedImageError

from receipt_generator import generate_order_image


BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "generated"
REFERENCE_DIR = BASE_DIR / "references"
OUTPUT_DIR.mkdir(exist_ok=True)
REFERENCE_DIR.mkdir(exist_ok=True)

# Always read the .env file located next to this bot.py and override stale
# BOT_TOKEN / TELEGRAM_PROXY values inherited from Windows or PyCharm.
load_dotenv(BASE_DIR / ".env", override=True)
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
TELEGRAM_PROXY = os.getenv("TELEGRAM_PROXY", "").strip() or None

MAX_REFERENCE_BYTES = 15 * 1024 * 1024
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


class OrderForm(StatesGroup):
    reference_image = State()
    amount = State()
    order_number = State()
    date_time = State()
    manual_date_time = State()


def date_choice_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📅 Подставить текущие дату и время", callback_data="dt:now")],
            [InlineKeyboardButton(text="✍️ Ввести дату и время вручную", callback_data="dt:manual")],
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


def validate_order_number(raw: str) -> str | None:
    value = raw.strip()
    if not value or len(value) > 40:
        return None
    if not re.fullmatch(r"[\wА-Яа-яЁё№/#.-]+", value, flags=re.UNICODE):
        return None
    return value


def parse_datetime(raw: str) -> datetime | None:
    value = raw.strip()
    for fmt in ("%d.%m.%Y %H:%M", "%d.%m.%y %H:%M", "%d.%m.%Y %H.%M"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def remove_reference(path_value: str | None) -> None:
    if not path_value:
        return
    try:
        path = Path(path_value).resolve()
        reference_root = REFERENCE_DIR.resolve()
        if path.parent == reference_root:
            path.unlink(missing_ok=True)
    except (OSError, ValueError):
        pass


async def clear_state_and_files(state: FSMContext) -> None:
    data = await state.get_data()
    remove_reference(data.get("reference_image_path"))
    await state.clear()


async def ask_amount(message: Message, state: FSMContext) -> None:
    await state.set_state(OrderForm.amount)
    await message.answer("Введи сумму для демонстрационного макета, например: 306 или 306,50")


async def begin_creation(message: Message, state: FSMContext) -> None:
    await clear_state_and_files(state)
    await state.set_state(OrderForm.reference_image)
    await message.answer(
        "Пришли фотографию-пример (JPG, PNG или WEBP).\n\n"
        "Я использую фото как ориентир общего термопринтерного оформления и пропорций бумаги. "
        "Название организации, логотипы, исходный текст и фискальные/банковские реквизиты не копируются: "
        "вместо них будут нейтральные заглушки.\n\n"
        "Результат — самостоятельный демонстрационный макет с нейтральной серой отметкой "
        "«ДЕМО-МАКЕТ» и пояснением, что он не является фискальным чеком и не подтверждает оплату.",\n\n"
        "Можно отправить /skip, чтобы продолжить без фотографии, или /cancel для отмены."
    )


async def receive_reference(message: Message, bot: Bot, state: FSMContext) -> bool:
    file_id: str | None = None
    original_name = "reference.jpg"

    if message.photo:
        file_id = message.photo[-1].file_id
        original_name = "reference.jpg"
    elif message.document:
        document = message.document
        if not (document.mime_type or "").lower().startswith("image/"):
            await message.answer("Это не изображение. Пришли JPG, PNG или WEBP.")
            return False
        original_name = document.file_name or "reference.png"
        if Path(original_name).suffix.lower() not in ALLOWED_IMAGE_EXTENSIONS:
            await message.answer("Поддерживаются только JPG, PNG и WEBP.")
            return False
        if document.file_size and document.file_size > MAX_REFERENCE_BYTES:
            await message.answer("Файл слишком большой. Максимальный размер — 15 МБ.")
            return False
        file_id = document.file_id
    else:
        await message.answer("Пришли фотографию-пример или отправь /skip.")
        return False

    if not file_id:
        await message.answer("Не удалось определить изображение. Попробуй отправить его ещё раз.")
        return False

    telegram_file = await bot.get_file(file_id)
    if telegram_file.file_size and telegram_file.file_size > MAX_REFERENCE_BYTES:
        await message.answer("Файл слишком большой. Максимальный размер — 15 МБ.")
        return False

    extension = Path(original_name).suffix.lower()
    if extension not in ALLOWED_IMAGE_EXTENSIONS:
        extension = ".jpg" if message.photo else ".png"

    destination = REFERENCE_DIR / f"ref_{message.chat.id}_{uuid.uuid4().hex}{extension}"
    try:
        await bot.download_file(telegram_file.file_path, destination=destination)
        with Image.open(destination) as source:
            source.load()
            image = ImageOps.exif_transpose(source)
            width, height = image.size
        if width < 100 or height < 100:
            raise ValueError("Изображение слишком маленькое. Нужен размер хотя бы 100×100 пикселей.")
        if width > 12000 or height > 12000:
            raise ValueError("Слишком большое разрешение. Уменьши картинку и отправь ещё раз.")
    except (UnidentifiedImageError, OSError):
        destination.unlink(missing_ok=True)
        await message.answer("Не получилось открыть файл. Пришли JPG, PNG или WEBP.")
        return False
    except ValueError as exc:
        destination.unlink(missing_ok=True)
        await message.answer(str(exc))
        return False
    except Exception:
        destination.unlink(missing_ok=True)
        raise

    old_data = await state.get_data()
    remove_reference(old_data.get("reference_image_path"))
    await state.update_data(reference_image_path=str(destination))
    await message.answer(
        f"Фото принято ({width}×{height}). Возьму общие пропорции и стиль термопринтерной бумаги;\nюридически значимые строки будут заменены заглушками.\n"
        "Теперь введи сумму для макета."
    )
    await ask_amount(message, state)
    return True


async def main() -> None:
    if not BOT_TOKEN or BOT_TOKEN == "PASTE_YOUR_BOT_TOKEN_HERE":
        raise RuntimeError(
            "Не найден рабочий BOT_TOKEN. Заполни .env рядом с bot.py: BOT_TOKEN=токен_от_BotFather"
        )

    session = AiohttpSession(proxy=TELEGRAM_PROXY, timeout=90)
    bot = Bot(token=BOT_TOKEN, session=session)
    dp = Dispatcher()

    try:
        me = await bot.get_me()
        print(f"Telegram connected: @{me.username} (bot id: {me.id})")
        await bot.delete_webhook(drop_pending_updates=False)

        @dp.message(CommandStart())
        async def command_start(message: Message, state: FSMContext) -> None:
            await clear_state_and_files(state)
            await message.answer(
                "Привет! Я создаю демонстрационные PNG-макеты заказов.\n\n"
                "Отправь /create, затем фото-пример, сумму и номер заказа. "
                "После этого выбери автоматическую или ручную дату и время.\n\n"
                "Фотография служит ориентиром общего оформления; реквизиты и идентифицирующие строки заменяются заглушками. "
                "На каждом результате будет нейтральная серая отметка «ДЕМО-МАКЕТ»."
            )

        @dp.message(Command("create"))
        async def command_create(message: Message, state: FSMContext) -> None:
            await begin_creation(message, state)

        @dp.message(Command("cancel"))
        async def command_cancel(message: Message, state: FSMContext) -> None:
            await clear_state_and_files(state)
            await message.answer("Создание отменено. Для нового макета отправь /create.")

        @dp.message(OrderForm.reference_image, Command("skip"))
        async def skip_reference(message: Message, state: FSMContext) -> None:
            await ask_amount(message, state)

        @dp.message(OrderForm.reference_image, F.photo)
        async def reference_photo(message: Message, bot: Bot, state: FSMContext) -> None:
            await receive_reference(message, bot, state)

        @dp.message(OrderForm.reference_image, F.document)
        async def reference_document(message: Message, bot: Bot, state: FSMContext) -> None:
            await receive_reference(message, bot, state)

        @dp.message(OrderForm.reference_image)
        async def reference_hint(message: Message) -> None:
            await message.answer("Сначала пришли фото-пример или отправь /skip. Для отмены — /cancel.")

        @dp.message(OrderForm.amount)
        async def receive_amount_message(message: Message, state: FSMContext) -> None:
            amount = parse_amount(message.text or "")
            if amount is None:
                await message.answer("Не понял сумму. Введи положительное число, например 1250,00.")
                return
            await state.update_data(amount=str(amount))
            await state.set_state(OrderForm.order_number)
            await message.answer("Теперь введи номер заказа (до 40 символов).")

        @dp.message(OrderForm.order_number)
        async def receive_order_number_message(message: Message, state: FSMContext) -> None:
            order_number = validate_order_number(message.text or "")
            if order_number is None:
                await message.answer("Номер слишком длинный или содержит недопустимые символы. Попробуй ещё раз.")
                return
            await state.update_data(order_number=order_number)
            await state.set_state(OrderForm.date_time)
            await message.answer("Как указать дату и время?", reply_markup=date_choice_keyboard())

        async def finish_generation(
            target_message: Message,
            state: FSMContext,
            order_datetime: datetime,
        ) -> None:
            data = await state.get_data()
            reference_path = data.get("reference_image_path")
            amount = Decimal(data["amount"])
            order_number = data["order_number"]
            safe_order = re.sub(r"[^\w.-]", "_", order_number, flags=re.UNICODE)[:24]
            output_path = OUTPUT_DIR / (
                f"order_{safe_order}_{target_message.chat.id}_{uuid.uuid4().hex[:8]}.png"
            )
            await state.clear()

            try:
                generate_order_image(
                    amount=amount,
                    order_number=order_number,
                    order_datetime=order_datetime,
                    output_path=output_path,
                    reference_image_path=reference_path,
                )
                await target_message.answer_document(
                    FSInputFile(output_path, filename="order_mockup_demo.png"),
                    caption=(
                        "ДЕМО-МАКЕТ. Не является фискальным чеком "
                        "и не подтверждает оплату или покупку."
                    ),
                )
            except Exception as exc:
                print(f"Image generation error: {type(exc).__name__}: {exc}")
                await target_message.answer("Не удалось создать PNG. Проверь файлы проекта и попробуй ещё раз.")
            finally:
                output_path.unlink(missing_ok=True)
                remove_reference(reference_path)

            await target_message.answer("Готово. Для следующего макета отправь /create.")

        @dp.callback_query(OrderForm.date_time, F.data.startswith("dt:"))
        async def date_time_choice(callback: CallbackQuery, state: FSMContext) -> None:
            choice = (callback.data or "").split(":", 1)[1]
            await callback.answer()

            if choice == "cancel":
                await clear_state_and_files(state)
                if callback.message:
                    await callback.message.edit_text("Создание отменено. Для нового макета отправь /create.")
                return

            if choice == "now":
                if callback.message:
                    await finish_generation(callback.message, state, datetime.now())
                return

            if choice == "manual":
                await state.set_state(OrderForm.manual_date_time)
                if callback.message:
                    await callback.message.edit_text(
                        "Введи дату и время в формате ДД.ММ.ГГГГ ЧЧ:ММ\n"
                        "Например: 21.12.2026 14:35"
                    )

        @dp.message(OrderForm.manual_date_time)
        async def receive_manual_datetime(message: Message, state: FSMContext) -> None:
            value = parse_datetime(message.text or "")
            if value is None:
                await message.answer("Формат не распознан. Пример: 21.12.2026 14:35.")
                return
            await finish_generation(message, state, value)

        @dp.message()
        async def fallback(message: Message) -> None:
            await message.answer("Для создания макета отправь /create. Для отмены — /cancel.")

        print("Bot polling started. Press Ctrl+C to stop.")
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())

    finally:
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Bot stopped by user.")
