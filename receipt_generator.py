"""Render an original, clearly marked demonstration order summary as PNG.

The image is not a fiscal receipt and is not proof of payment or purchase.
"""
from __future__ import annotations

import runpy
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit

import qrcode
from PIL import Image, ImageDraw, ImageFont

CONFIG_PATH = Path(__file__).with_name("mockup_config.py")

PAPER_WIDTH = 760
MARGIN = 42
PAPER = (255, 255, 255)
INK = (18, 18, 18)
MUTED = (80, 80, 80)


def load_mockup_config() -> SimpleNamespace:
    """Load editable settings fresh for every generated image."""
    if not CONFIG_PATH.is_file():
        raise FileNotFoundError(f"Не найден файл настроек: {CONFIG_PATH}")
    return SimpleNamespace(**runpy.run_path(str(CONFIG_PATH)))


cfg = load_mockup_config()


def get_mockup_label() -> str:
    """Return a mandatory sample label, optionally preceded by a short phrase."""
    custom_text = str(getattr(cfg, "MOCKUP_LABEL_TEXT", "")).strip()
    if len(custom_text) > 28 or "\n" in custom_text or "\r" in custom_text:
        raise ValueError("MOCKUP_LABEL_TEXT: максимум 28 символов в одной строке.")
    return f"{custom_text} — УЧЕБНЫЙ ПРИМЕР" if custom_text else "УЧЕБНЫЙ ПРИМЕР"


def load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Load a Cyrillic-capable font on Windows or Linux."""
    names = (
        ["consolab.ttf", "courbd.ttf", "arialbd.ttf"]
        if bold else ["consola.ttf", "cour.ttf", "arial.ttf"]
    )
    candidates = [f"C:/Windows/Fonts/{name}" for name in names]
    candidates += (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationMono-Bold.ttf",
        ] if bold else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationMono-Regular.ttf",
        ]
    )
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def format_money(amount: Decimal) -> str:
    return f"{amount:,.2f}".replace(",", " ").replace(".", ",") + " ₽"


def text_width(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> int:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0]


def wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    """Wrap words and long strings to the printable width."""
    words = str(text).split()
    if not words:
        return [""]
    output: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if text_width(draw, candidate, font) <= max_width:
            current = candidate
            continue
        if current:
            output.append(current)
            current = ""
        if text_width(draw, word, font) <= max_width:
            current = word
            continue
        chunk = ""
        for char in word:
            trial = chunk + char
            if chunk and text_width(draw, trial, font) > max_width:
                output.append(chunk)
                chunk = char
            else:
                chunk = trial
        current = chunk
    if current:
        output.append(current)
    return output


def make_demo_link_qr(url: str) -> Image.Image:
    """Create an optional QR code for an informational HTTPS page only."""
    value = str(url).strip()
    if len(value) > 2048:
        raise ValueError("QR_URL слишком длинная (максимум 2048 символов).")
    try:
        parts = urlsplit(value)
    except ValueError as exc:
        raise ValueError("QR_URL должна быть корректной HTTPS-ссылкой.") from exc
    if (
        parts.scheme.lower() != "https"
        or not parts.hostname
        or parts.username
        or parts.password
    ):
        raise ValueError("QR_URL должна быть HTTPS-ссылкой на информационную страницу.")
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=5,
        border=2,
    )
    qr.add_data(value)
    qr.make(fit=True)
    result = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    result.thumbnail((170, 170))
    return result


def _quantity_number(value: str) -> Decimal:
    """Read the leading quantity number, defaulting to one."""
    token = str(value).strip().split()[0].replace(",", ".") if str(value).strip() else "1"
    try:
        number = Decimal(token)
        return number if number.is_finite() and number > 0 else Decimal("1")
    except (InvalidOperation, ValueError):
        return Decimal("1")


def generate_order_image(
    amount: Decimal,
    order_number: str,
    order_datetime,
    output_path: str | Path,
    reference_image_path: str | Path | None = None,
) -> Path:
    """Build a tall thermal-paper-style PNG with conspicuous sample markings."""
    global cfg
    cfg = load_mockup_config()

    amount = Decimal(amount).quantize(Decimal("0.01"))
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    regular = load_font(19)
    small = load_font(16)
    bold = load_font(23, bold=True)
    total_font = load_font(48, bold=True)
    warning_font = load_font(23, bold=True)

    scratch = Image.new("RGB", (PAPER_WIDTH, 100), PAPER)
    measure = ImageDraw.Draw(scratch)
    max_width = PAPER_WIDTH - 2 * MARGIN
    rows: list[tuple[str, ImageFont.ImageFont, str, tuple[int, int, int], int]] = []

    def add(
        value: str,
        font: ImageFont.ImageFont = regular,
        align: str = "left",
        color: tuple[int, int, int] = INK,
        gap: int = 0,
    ) -> None:
        for line in wrap_text(measure, str(value), font, max_width):
            bbox = measure.textbbox((0, 0), "Аg", font=font)
            height = max(26, bbox[3] - bbox[1] + 8) + gap
            rows.append((line, font, align, color, height))

    def pair(label: str, value: str) -> None:
        """Draw a labelled value on one line, wrapping safely if necessary."""
        add(f"{label}: {value}", regular)

    def blank(height: int = 7) -> None:
        rows.append(("", small, "left", MUTED, height))

    def separator() -> None:
        blank(3)
        add("—" * 43, small, "center", MUTED)
        blank(3)

    label = get_mockup_label()

    # Mandatory visual warning at the very top.
    add(label, warning_font, "center", INK, 2)
    add("НЕ ФИСКАЛЬНЫЙ ДОКУМЕНТ • НЕ ПОДТВЕРЖДАЕТ ОПЛАТУ", small, "center", MUTED)
    separator()

    # Seller / project information.
    add(str(getattr(cfg, "PROJECT_TITLE", "ДЕМО-СЕРВИС ЗАКАЗОВ")), bold, "center")
    add(str(getattr(cfg, "PROJECT_SUBTITLE", "Учебный пример оформления заказа")), small, "center")
    pair("Контакт", str(getattr(cfg, "CONTACT_LINE", "demo@example.invalid")))
    address = str(getattr(cfg, "STORE_ADDRESS", "Адрес не указан — учебный пример")).strip()
    if address:
        add(address, small, "center", MUTED)
    separator()

    # Order details.
    add(str(getattr(cfg, "DOCUMENT_TITLE", "СВОДКА ЗАКАЗА")), bold, "center")
    pair(str(getattr(cfg, "ORDER_NUMBER_LABEL", "Номер заказа")), order_number)
    pair(str(getattr(cfg, "DATE_LABEL", "Дата")), order_datetime.strftime("%d.%m.%Y"))
    pair(str(getattr(cfg, "TIME_LABEL", "Время")), order_datetime.strftime("%H:%M"))
    pair(str(getattr(cfg, "TYPE_LABEL", "Тип заказа")), str(getattr(cfg, "TYPE_VALUE", "Учебный пример")))
    separator()

    # Item details and arithmetic.
    add("ПОЗИЦИИ ЗАКАЗА", bold)
    item_title = str(getattr(cfg, "ITEM_TITLE", "Демонстрационная позиция"))
    add(item_title, bold)
    item_description = str(getattr(cfg, "ITEM_DESCRIPTION", "Пример описания товара или услуги"))
    add(item_description, small)
    quantity_text = str(getattr(cfg, "QUANTITY_VALUE", "1 шт."))
    quantity = _quantity_number(quantity_text)
    unit_price = (amount / quantity).quantize(Decimal("0.01"))
    pair(str(getattr(cfg, "QUANTITY_LABEL", "Количество")), quantity_text)
    pair(str(getattr(cfg, "UNIT_PRICE_LABEL", "Цена за единицу")), format_money(unit_price))
    pair(str(getattr(cfg, "LINE_TOTAL_LABEL", "Стоимость позиции")), format_money(amount))
    for extra_line in getattr(cfg, "EXTRA_LINES", []):
        add(str(extra_line), small)
    separator()

    # Summary totals. These are sample calculations based on the entered amount.
    add("РАСЧЁТ СУММЫ (УЧЕБНЫЙ)", bold)
    pair(str(getattr(cfg, "SUBTOTAL_LABEL", "Промежуточный итог")), format_money(amount))
    pair(
        str(getattr(cfg, "DISCOUNT_LABEL", "Скидка (пример)")),
        str(getattr(cfg, "DISCOUNT_VALUE", "0,00 ₽")),
    )
    add(str(getattr(cfg, "TOTAL_TITLE", "ИТОГО В МАКЕТЕ")), bold)
    add(format_money(amount), total_font, "right", INK, 2)
    add("Сумма приведена только для примера.", small, "right", MUTED)
    separator()

    # Fulfilment and customer information.
    add(str(getattr(cfg, "ORDER_INFO_TITLE", "ДОПОЛНИТЕЛЬНЫЕ СВЕДЕНИЯ")), bold)
    pair(
        str(getattr(cfg, "FULFILLMENT_LABEL", "Способ получения")),
        str(getattr(cfg, "FULFILLMENT_VALUE", "Не применяется")),
    )
    pair(
        str(getattr(cfg, "CUSTOMER_LABEL", "Покупатель")),
        str(getattr(cfg, "CUSTOMER_VALUE", "Не указан")),
    )
    pair(
        str(getattr(cfg, "DELIVERY_LABEL", "Доставка")),
        str(getattr(cfg, "DELIVERY_VALUE", "Не рассчитывается")),
    )
    separator()

    # Payment details are intentionally non-assertive.
    add(str(getattr(cfg, "PAYMENT_TITLE", "ИНФОРМАЦИЯ ОБ ОПЛАТЕ")), bold)
    pair(
        str(getattr(cfg, "PAYMENT_METHOD_LABEL", "Способ оплаты")),
        str(getattr(cfg, "PAYMENT_METHOD_VALUE", "Не применяется")),
    )
    pair(
        str(getattr(cfg, "PAYMENT_STATUS_LABEL", "Статус оплаты")),
        str(getattr(cfg, "PAYMENT_STATUS_VALUE", "Не проверяется ботом")),
    )
    add(str(getattr(cfg, "TAX_NOTE", "Налоговые сведения не рассчитываются")), small)
    add("Фискальные реквизиты отсутствуют.", small, "left", MUTED)
    separator()

    # Optional informational QR, never a payment or fiscal verification QR.
    qr_url = str(getattr(cfg, "QR_URL", "")).strip()
    qr_image = make_demo_link_qr(qr_url) if qr_url else None
    if qr_image is not None:
        add("QR-КОД: ИНФОРМАЦИОННАЯ СТРАНИЦА", small, "center", MUTED)
        blank(5)

    add("УЧЕБНЫЕ ДАННЫЕ • НЕ ДЛЯ ПОДТВЕРЖДЕНИЯ ПОКУПКИ", bold, "center")
    add("Не является кассовым чеком или подтверждением платежа.", small, "center", MUTED, 5)

    content_height = 30 + sum(row[4] for row in rows) + (qr_image.height + 16 if qr_image else 0) + 35
    canvas = Image.new("RGB", (PAPER_WIDTH, content_height), PAPER)
    draw = ImageDraw.Draw(canvas)
    y = 18

    # Add a thin frame around the page and a strong top sample marking.
    draw.rectangle((12, 12, PAPER_WIDTH - 13, canvas.height - 13), outline=(185, 185, 185), width=2)
    for text, font, align, color, row_height in rows:
        if text:
            width = text_width(draw, text, font)
            if align == "center":
                x = (PAPER_WIDTH - width) // 2
            elif align == "right":
                x = PAPER_WIDTH - MARGIN - width
            else:
                x = MARGIN
            draw.text((x, y), text, font=font, fill=color)
        y += row_height

    if qr_image is not None:
        y += 6
        canvas.paste(qr_image, ((PAPER_WIDTH - qr_image.width) // 2, y))
        y += qr_image.height

    canvas.save(output_path, format="PNG", optimize=True, dpi=(203, 203))
    return output_path
