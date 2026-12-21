"""Render an original, clearly marked demonstration order mockup."""
from __future__ import annotations

import re
import runpy
from datetime import datetime
from decimal import Decimal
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

# ============================================================
# EDIT YOUR DOCUMENT TEXT HERE.
#
# Supported automatic fields:
#   {number} / {order_number} - order number entered in Telegram
#   {date}                    - date
#   {time}                    - time
#   {datetime}                - date and time together
#   {amount}                 - amount entered in Telegram
#   {qr_url}                 - link configured in mockup_config.py
#
# Put [[QR]] on a separate line where the QR image should appear.
# Lines beginning with "# " are bold headings.
# Lines beginning with "> " are centered.
# A line with "---" becomes a divider.
# ============================================================

ORDER_TEMPLATE = """# УЧЕБНЫЙ ЗАКАЗ

Название учебного проекта
Описание примера или товара

Номер заказа: {number}
Дата: {date}
Время: {time}
Дата и время: {datetime}
Сумма для примера: {amount}

---

# ИНФОРМАЦИЯ О ЗАКАЗЕ

Здесь напиши описание своего заказа.
Можно свободно менять и добавлять обычные строки.

Информационная страница: {qr_url}
[[QR]]
"""


def load_mockup_config() -> SimpleNamespace:
    """Load current marking and QR settings for each generated image."""
    if not CONFIG_PATH.is_file():
        raise FileNotFoundError(f"Не найден файл настроек: {CONFIG_PATH}")
    return SimpleNamespace(**runpy.run_path(str(CONFIG_PATH)))


cfg = load_mockup_config()


def get_mockup_label() -> str:
    """Return a short custom label followed by a permanent sample indication."""
    custom_text = str(getattr(cfg, "MOCKUP_LABEL_TEXT", "")).strip()
    if len(custom_text) > 28 or "\n" in custom_text or "\r" in custom_text:
        raise ValueError("MOCKUP_LABEL_TEXT: максимум 28 символов в одну строку.")
    return f"{custom_text} — УЧЕБНЫЙ ПРИМЕР" if custom_text else "УЧЕБНЫЙ ПРИМЕР"


def load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Load a Cyrillic-capable mono font on Windows or Linux."""
    if bold:
        candidates = [
            "C:/Windows/Fonts/consolab.ttf",
            "C:/Windows/Fonts/courbd.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationMono-Bold.ttf",
        ]
    else:
        candidates = [
            "C:/Windows/Fonts/consola.ttf",
            "C:/Windows/Fonts/cour.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationMono-Regular.ttf",
        ]
    for font_path in candidates:
        try:
            return ImageFont.truetype(font_path, size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def format_money(amount: Decimal) -> str:
    return f"{amount:,.2f}".replace(",", " ").replace(".", ",") + " ₽"


def text_width(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
) -> int:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0]


def wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    """Wrap words and long unbroken strings to fit the image width."""
    words = str(text).split()
    if not words:
        return [""]
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if text_width(draw, candidate, font) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
            current = ""
        if text_width(draw, word, font) <= max_width:
            current = word
            continue
        chunk = ""
        for char in word:
            trial = chunk + char
            if chunk and text_width(draw, trial, font) > max_width:
                lines.append(chunk)
                chunk = char
            else:
                chunk = trial
        current = chunk
    if current:
        lines.append(current)
    return lines


def make_demo_link_qr(url: str) -> Image.Image:
    """Create a QR code for an HTTPS information page used by the demo."""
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
        raise ValueError(
            "QR_URL должна быть HTTPS-ссылкой на информационную страницу."
        )

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=5,
        border=2,
    )
    qr.add_data(value)
    qr.make(fit=True)
    image = qr.make_image(
        fill_color="black",
        back_color="white",
    ).convert("RGB")
    image.thumbnail((180, 180))
    return image


def render_template(
    amount: Decimal,
    order_number: str,
    order_datetime: datetime,
) -> list[str]:
    """Substitute only order values into the code-defined text template."""
    template = ORDER_TEMPLATE
    if not template.strip():
        raise ValueError("ORDER_TEMPLATE в receipt_generator.py пустой.")
    if len(template) > 12000:
        raise ValueError("ORDER_TEMPLATE слишком большой: максимум 12000 символов.")

    # This project renders an original order mockup, not a fiscal receipt
    # or bank/payment confirmation.
    forbidden = re.compile(
        r"кассов(?:ый|ого)\s+чек|фискальн\w*|оплачено|"
        r"оплата\s+(?:получена|подтверждена|прошла)|"
        r"плат[её]ж\s+подтвержд[её]н|успешн\w*\s+оплат|"
        r"\bИНН\b|\bКПП\b|РН\s*ККТ|\bФН\b|\bФД\b|\bФП\b",
        flags=re.IGNORECASE,
    )
    if forbidden.search(template):
        raise ValueError(
            "ORDER_TEMPLATE должен описывать самостоятельный учебный заказ, "
            "а не настоящий фискальный чек или банковское подтверждение."
        )

    qr_url = str(getattr(cfg, "QR_URL", "")).strip()
    values = {
        "number": order_number,
        "order_number": order_number,
        "date": order_datetime.strftime("%d.%m.%Y"),
        "time": order_datetime.strftime("%H:%M"),
        "datetime": order_datetime.strftime("%d.%m.%Y %H:%M"),
        "amount": format_money(amount),
        "qr_url": qr_url,
    }

    placeholders = re.findall(r"\{([^{}]+)\}", template)
    unknown = sorted(set(placeholders) - set(values))
    if unknown:
        raise ValueError(
            "Неизвестный плейсхолдер: "
            + ", ".join("{" + item + "}" for item in unknown)
            + ". Доступны: {number}, {date}, {time}, {datetime}, {amount}, {qr_url}."
        )

    try:
        rendered = template.format_map(values)
    except (KeyError, ValueError) as exc:
        raise ValueError(f"Ошибка шаблона: {exc}") from exc

    if "{" in rendered or "}" in rendered:
        raise ValueError("В шаблоне остались незакрытые фигурные скобки.")

    if rendered.splitlines().count("[[QR]]") != 1:
        raise ValueError("Добавь ровно одну строку [[QR]] в ORDER_TEMPLATE.")

    return rendered.splitlines()


def generate_order_image(
    amount: Decimal,
    order_number: str,
    order_datetime: datetime,
    output_path: str | Path,
    reference_image_path: str | Path | None = None,
) -> Path:
    """Render the code-defined template with dynamic fields and a QR."""
    global cfg
    cfg = load_mockup_config()

    lines = render_template(amount, order_number, order_datetime)
    qr_image = make_demo_link_qr(str(getattr(cfg, "QR_URL", "")))

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    regular = load_font(19)
    small = load_font(16)
    bold = load_font(24, bold=True)
    footer_font = load_font(16, bold=True)

    scratch = Image.new("RGB", (PAPER_WIDTH, 100), PAPER)
    measure = ImageDraw.Draw(scratch)
    content_width = PAPER_WIDTH - 2 * MARGIN

    rows: list[
        tuple[str, ImageFont.ImageFont, str, tuple[int, int, int], int]
    ] = []

    def add(
        text: str,
        font: ImageFont.ImageFont = regular,
        align: str = "left",
        color: tuple[int, int, int] = INK,
        gap: int = 0,
    ) -> None:
        for line in wrap_text(measure, text, font, content_width):
            bbox = measure.textbbox((0, 0), "Аg", font=font)
            line_height = max(27, bbox[3] - bbox[1] + 8) + gap
            rows.append((line, font, align, color, line_height))

    def blank(height: int = 10) -> None:
        rows.append(("", small, "left", MUTED, height))

    first_text_line = True
    for template_line in lines:
        stripped = template_line.strip()

        if not stripped:
            blank(12)
        elif stripped == "[[QR]]":
            rows.append(("[[QR]]", small, "center", MUTED, qr_image.height + 12))
            first_text_line = False
        elif stripped == "---":
            add("-" * 44, small, "center", MUTED)
            blank(5)
        elif stripped.startswith("# "):
            add(stripped[2:], bold, "left", INK, 2)
            first_text_line = False
        elif stripped.startswith("> "):
            add(stripped[2:], small, "center", MUTED)
            first_text_line = False
        elif first_text_line:
            add(stripped, bold, "center", INK, 2)
            first_text_line = False
        else:
            add(stripped, regular)

    label = get_mockup_label()
    footer_lines = (
        f"{label} • НЕ ЯВЛЯЕТСЯ ФИСКАЛЬНЫМ ДОКУМЕНТОМ",
        "НЕ ПОДТВЕРЖДАЕТ ОПЛАТУ ИЛИ ПОКУПКУ",
    )
    footer_height = 10
    for footer_line in footer_lines:
        footer_height += len(
            wrap_text(measure, footer_line, footer_font, content_width)
        ) * 23

    page_height = max(
        220,
        22 + sum(row[4] for row in rows) + 10 + footer_height + 18,
    )
    canvas = Image.new("RGB", (PAPER_WIDTH, page_height), PAPER)
    draw = ImageDraw.Draw(canvas)
    y = 22

    for text, font, align, color, row_height in rows:
        if text == "[[QR]]":
            canvas.paste(
                qr_image,
                ((PAPER_WIDTH - qr_image.width) // 2, y),
            )
            y += qr_image.height + 12
            continue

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
        else:
            y += row_height

    y += 10
    for footer_line in footer_lines:
        for line in wrap_text(draw, footer_line, footer_font, content_width):
            width = text_width(draw, line, footer_font)
            draw.text(
                ((PAPER_WIDTH - width) // 2, y),
                line,
                font=footer_font,
                fill=MUTED,
            )
            y += 23

    if y + 18 > canvas.height:
        extended = Image.new("RGB", (PAPER_WIDTH, y + 18), PAPER)
        extended.paste(canvas, (0, 0))
        canvas = extended

    canvas.save(output_path, format="PNG", optimize=True, dpi=(203, 203))
    return output_path
