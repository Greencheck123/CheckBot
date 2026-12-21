"""Create a thermal-printer-style demonstration order slip.

The uploaded reference image is inspected only for page proportions. Its text,
brand, logos, fiscal/tax/banking identifiers and QR code are not copied,
removed, or replaced. Generated files use a subdued gray demo label and clearly
state that they are not fiscal receipts or proof of payment.
"""
from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Iterable

import qrcode
from PIL import Image, ImageDraw, ImageFont, ImageOps

PAPER_WIDTH = 760
MARGIN = 42
PAPER = (255, 255, 255)
INK = (18, 18, 18)
MUTED = (80, 80, 80)
WARNING = (92, 92, 92)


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


def reference_aspect_ratio(reference_image_path: str | Path | None) -> float:
    """Read geometry only; never use the reference pixels in the final image."""
    fallback_ratio = 2.45
    if not reference_image_path:
        return fallback_ratio
    try:
        with Image.open(reference_image_path) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((600, 900))
            width, height = image.size
            if width < 2 or height < 2:
                return fallback_ratio
            gray = ImageOps.grayscale(image)
            # Estimate the white sheet against a darker desk/background.
            mask = gray.point(lambda px: 255 if px >= 210 else 0)
            bounds = mask.getbbox()
            if bounds:
                left, top, right, bottom = bounds
                box_w = max(1, right - left)
                box_h = max(1, bottom - top)
                ratio = box_h / box_w
                if 1.25 <= ratio <= 5.0:
                    return max(1.7, min(3.8, ratio))
            return max(1.7, min(3.8, height / width))
    except (OSError, ValueError):
        return fallback_ratio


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
    """Wrap text, including long placeholder tokens, to fit the receipt width."""
    words = text.split()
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


def make_demo_qr(order_number: str, amount: Decimal, order_datetime: datetime) -> Image.Image:
    """Create a QR that contains demo metadata only; it is not a payment QR."""
    payload = {
        "kind": "DEMO_ORDER_MOCKUP",
        "not_original": True,
        "not_payment": True,
        "order_number": order_number,
        "amount": str(amount),
        "currency": "RUB",
        "datetime": order_datetime.isoformat(timespec="minutes"),
    }
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=5,
        border=2,
    )
    qr.add_data(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    qr.make(fit=True)
    result = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    result.thumbnail((190, 190))
    return result


def add_demo_watermark(image: Image.Image) -> Image.Image:
    """Add a subdued gray demo watermark instead of red copy warnings."""
    base = image.convert("RGBA")
    width, height = base.size
    overlay = Image.new("RGBA", base.size, (255, 255, 255, 0))
    phrase = "ДЕМО-МАКЕТ"
    font = load_font(28, bold=True)
    measure = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    box = measure.textbbox((0, 0), phrase, font=font)
    tile_w = box[2] - box[0] + 42
    tile_h = box[3] - box[1] + 24
    tile = Image.new("RGBA", (tile_w, tile_h), (255, 255, 255, 0))
    ImageDraw.Draw(tile).text((18, 7), phrase, font=font, fill=(95, 95, 95, 24))
    tile = tile.rotate(25, expand=True, resample=Image.Resampling.BICUBIC)
    # Use just a few widely spaced marks so the receipt remains easy to read.
    for y in range(160, height, 520):
        x = max(8, (width - tile.width) // 2)
        overlay.alpha_composite(tile, (x, y))
    return Image.alpha_composite(base, overlay).convert("RGB")


def generate_order_image(
    amount: Decimal,
    order_number: str,
    order_datetime: datetime,
    output_path: str | Path,
    reference_image_path: str | Path | None = None,
) -> Path:
    """Build a new thermal-style demo slip using only the reference aspect ratio.

    This is not a replica of the uploaded document. Brand and legally meaningful
    receipt details are replaced with generic placeholders. The output has a
    subdued gray DEMO-MOCKUP label and a clear no-proof-of-payment disclaimer.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    regular = load_font(20)
    small = load_font(17)
    bold = load_font(25, bold=True)
    total_font = load_font(54, bold=True)
    order_font = load_font(76, bold=True)
    warning_font = load_font(22, bold=True)

    scratch = Image.new("RGB", (PAPER_WIDTH, 100), PAPER)
    measure = ImageDraw.Draw(scratch)
    content_width = PAPER_WIDTH - 2 * MARGIN
    rows: list[tuple[str, ImageFont.ImageFont, str, tuple[int, int, int], int]] = []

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

    def blank(height: int = 8) -> None:
        rows.append(("", small, "left", MUTED, height))

    def separator() -> None:
        blank(5)
        add("-" * 47, small, "center", MUTED)
        blank(5)

    # Thermal-printer-inspired composition with neutral placeholder content.
    add("ДЕМО-СЕРВИС ЗАКАЗОВ", bold, "center")
    add("[НАЗВАНИЕ ОРГАНИЗАЦИИ — ЗАГЛУШКА]", small, "center")
    add("[АДРЕС И КОНТАКТЫ — ЗАГЛУШКА]", small, "center")
    add("ДЕМО-МАКЕТ • НЕ ФИСКАЛЬНЫЙ ДОКУМЕНТ", small, "center", MUTED, 3)
    separator()

    add("ДОКУМЕНТ ЗАКАЗА", bold)
    add(f"НОМЕР ЗАКАЗА: {order_number}")
    add(f"ДАТА: {order_datetime.strftime('%d.%m.%Y')}")
    add(f"ВРЕМЯ: {order_datetime.strftime('%H:%M')}")
    add("ИДЕНТИФИКАТОР ДОКУМЕНТА: [ДЕМО-ЗАГЛУШКА]")
    separator()

    add("ПОЗИЦИЯ                         СУММА", bold)
    add("Демонстрационная позиция")
    add(f"Количество: 1 шт.                 {format_money(amount)}")
    separator()

    add("ИТОГО", bold)
    add(format_money(amount), total_font, "right", INK, 4)
    add("СУММА К ОПЛАТЕ: [НЕ ЯВЛЯЕТСЯ ПЛАТЕЖОМ]")
    separator()

    add("ДАННЫЕ ОПЕРАЦИИ", bold)
    add("Способ оплаты: [ЗАГЛУШКА]")
    add("Статус: ДЕМОНСТРАЦИОННЫЙ МАКЕТ")
    add("Банковские и фискальные данные: [НЕ ПРИМЕНЯЮТСЯ]")
    add("Регистрационные реквизиты: [ЗАГЛУШКА]")
    separator()

    add("НОМЕР ЗАКАЗА", bold, "center")
    add(order_number, order_font, "center", INK, 2)
    add("СОХРАНИТЕ МАКЕТ ДЛЯ ПРИМЕРА", small, "center")
    add("ДАННЫЕ ВЫМЫШЛЕНЫ / РЕКВИЗИТЫ НЕ УКАЗАНЫ", small, "center")
    separator()

    add("QR-КОД СОДЕРЖИТ ТОЛЬКО ДЕМО-ДАННЫЕ", small, "center", MUTED)
    qr_image = make_demo_qr(order_number, amount, order_datetime)

    content_height = 30 + sum(row[4] for row in rows) + 24 + qr_image.height + 115
    desired_height = int(PAPER_WIDTH * reference_aspect_ratio(reference_image_path))
    page_height = max(content_height, desired_height)
    blank_count = sum(1 for row in rows if not row[0])
    extra = max(0, page_height - content_height)
    per_blank, remainder = divmod(extra, max(1, blank_count))

    canvas = Image.new("RGB", (PAPER_WIDTH, page_height), PAPER)
    draw = ImageDraw.Draw(canvas)
    y = 22

    # Neutral gray top banner.
    banner = "ДЕМО-МАКЕТ"
    bw = text_width(draw, banner, warning_font)
    bh = 43
    bx0 = (PAPER_WIDTH - min(PAPER_WIDTH - 2 * MARGIN, bw + 26)) // 2
    bx1 = PAPER_WIDTH - bx0
    draw.rectangle((bx0, y, bx1, y + bh), outline=MUTED, width=2)
    draw.text(((PAPER_WIDTH - bw) // 2, y + 6), banner, font=warning_font, fill=MUTED)
    y += bh + 15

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
        else:
            y += row_height + per_blank
            if remainder:
                y += 1
                remainder -= 1

    y += 12
    qr_x = (PAPER_WIDTH - qr_image.width) // 2
    canvas.paste(qr_image, (qr_x, y))
    y += qr_image.height + 13

    footer = "НЕ ПОДТВЕРЖДАЕТ ОПЛАТУ ИЛИ ПОКУПКУ"
    footer_font = load_font(18, bold=True)
    fw = text_width(draw, footer, footer_font)
    draw.text(((PAPER_WIDTH - fw) // 2, y), footer, font=footer_font, fill=MUTED)
    y += 31
    second_footer = "ДЕМО-МАКЕТ • НЕ ФИСКАЛЬНЫЙ ДОКУМЕНТ"
    sfw = text_width(draw, second_footer, small)
    draw.text(((PAPER_WIDTH - sfw) // 2, y), second_footer, font=small, fill=MUTED)
    y += 30

    if y + 18 > canvas.height:
        extended = Image.new("RGB", (PAPER_WIDTH, y + 18), PAPER)
        extended.paste(canvas, (0, 0))
        canvas = extended

    canvas = add_demo_watermark(canvas)
    canvas.save(output_path, format="PNG", optimize=True, dpi=(203, 203))
    return output_path
