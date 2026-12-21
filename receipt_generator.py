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
from PIL import Image, ImageDraw, ImageFont, ImageOps


CONFIG_PATH = Path(__file__).with_name("mockup_config.py")
TEMPLATE_PATH = Path(__file__).with_name("mockup_template.txt")

PAPER_WIDTH = 760
MARGIN = 42
PAPER = (255, 255, 255)
INK = (18, 18, 18)
MUTED = (80, 80, 80)


def load_mockup_config() -> SimpleNamespace:
    """Load current marking settings."""
    if not CONFIG_PATH.is_file():
        raise FileNotFoundError(f"Не найден файл настроек: {CONFIG_PATH}")
    return SimpleNamespace(**runpy.run_path(str(CONFIG_PATH)))


cfg = load_mockup_config()


def get_mockup_label() -> str:
    """Return user wording followed by a permanent sample indication."""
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


def reference_aspect_ratio(reference_image_path: str | Path | None) -> float:
    """Read geometry only; never use reference pixels in the final image."""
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
    """Wrap text, including long words, to fit the image width."""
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
    """Create a QR code for an informational HTTPS page used by the demo."""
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
            "QR_URL должна быть HTTPS-ссылкой на информационную страницу "
            "учебного проекта, а не платёжной ссылкой."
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

def load_and_fill_template(
    amount: Decimal,
    order_number: str,
    order_datetime: datetime,
) -> list[str]:
    """Load the user template and replace only the supported dynamic fields."""
    if not TEMPLATE_PATH.is_file():
        raise FileNotFoundError(
            f"Не найден {TEMPLATE_PATH.name}. Положи его рядом с bot.py."
        )

    template = TEMPLATE_PATH.read_text(encoding="utf-8-sig")
    if not template.strip():
        raise ValueError("Файл mockup_template.txt пустой.")
    if len(template) > 12000:
        raise ValueError("Шаблон слишком большой: максимум 12000 символов.")

    # Keep the custom layout suitable for an illustrative sample, not a payment
    # confirmation or a replica of a real fiscal receipt.
    forbidden = re.compile(
        r"кассов(?:ый|ого)\s+чек|фискальн\w*|оплачено|"
        r"оплата\s+(?:получена|подтверждена|прошла)|"
        r"плат[её]ж\s+подтвержд[её]н|успешн\w*\s+оплат|"
        r"\bИНН\b|\bКПП\b|РН\s*ККТ|\bФН\b|\bФД\b|\bФП\b",
        flags=re.IGNORECASE,
    )
    if forbidden.search(template):
        raise ValueError(
            "Шаблон содержит фразы или реквизиты, которые могут выдать "
            "макет за настоящий платёжный/фискальный документ. "
            "Используй текст учебного заказа."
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
            + ". Доступны: {number}, {date}, {time}, {datetime}, {amount}."
        )

    try:
        rendered = template.format_map(values)
    except (KeyError, ValueError) as exc:
        raise ValueError(f"Ошибка шаблона: {exc}") from exc

    if "{" in rendered or "}" in rendered:
        raise ValueError("В шаблоне остались незакрытые фигурные скобки.")
    return rendered.splitlines()


def add_demo_watermark(image: Image.Image, phrase: str) -> Image.Image:
    """Add permanent gray sample markings to the generated page."""
    base = image.convert("RGBA")
    width, height = base.size
    overlay = Image.new("RGBA", base.size, (255, 255, 255, 0))
    font = load_font(28, bold=True)
    measure = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    box = measure.textbbox((0, 0), phrase, font=font)
    tile_w = box[2] - box[0] + 42
    tile_h = box[3] - box[1] + 24
    tile = Image.new("RGBA", (tile_w, tile_h), (255, 255, 255, 0))
    ImageDraw.Draw(tile).text(
        (18, 7),
        phrase,
        font=font,
        fill=(95, 95, 95, 34),
    )
    tile = tile.rotate(25, expand=True, resample=Image.Resampling.BICUBIC)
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
    """Render the custom text template with order data in a marked sample."""
    global cfg
    cfg = load_mockup_config()
    label = get_mockup_label()
    template_lines = load_and_fill_template(amount, order_number, order_datetime)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    regular = load_font(19)
    small = load_font(17)
    bold = load_font(24, bold=True)
    warning_font = load_font(21, bold=True)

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
    for template_line in template_lines:
        stripped = template_line.strip()
        if not stripped:
            blank(12)
            continue
        if stripped == "---":
            add("-" * 44, small, "center", MUTED)
            blank(5)
            continue
        if stripped.startswith("# "):
            add(stripped[2:], bold, "left", INK, 2)
            first_text_line = False
            continue
        if stripped.startswith("> "):
            add(stripped[2:], small, "center", MUTED)
            first_text_line = False
            continue
        if first_text_line:
            add(stripped, bold, "center", INK, 2)
            first_text_line = False
        else:
            add(stripped, regular)

    # Reserve room for the permanent sample mark, link QR, and disclaimer.
    content_height = 430 + sum(row[4] for row in rows)
    desired_height = int(PAPER_WIDTH * reference_aspect_ratio(reference_image_path))
    page_height = max(content_height, desired_height)
    blank_count = sum(1 for row in rows if not row[0])
    extra = max(0, page_height - content_height)
    per_blank, remainder = divmod(extra, max(1, blank_count))

    canvas = Image.new("RGB", (PAPER_WIDTH, page_height), PAPER)
    draw = ImageDraw.Draw(canvas)
    y = 22

    # Permanent top label; it is deliberately not part of the editable text file.
    bw = text_width(draw, label, warning_font)
    bh = 43
    bx0 = (PAPER_WIDTH - min(PAPER_WIDTH - 2 * MARGIN, bw + 26)) // 2
    bx1 = PAPER_WIDTH - bx0
    draw.rectangle((bx0, y, bx1, y + bh), outline=MUTED, width=2)
    draw.text(
        ((PAPER_WIDTH - bw) // 2, y + 6),
        label,
        font=warning_font,
        fill=MUTED,
    )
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

    y += 10
    qr_caption = "QR-КОД: ССЫЛКА НА УЧЕБНЫЙ ПРОЕКТ"
    qr_caption_font = load_font(17, bold=True)
    qr_caption_width = text_width(draw, qr_caption, qr_caption_font)
    draw.text(
        ((PAPER_WIDTH - qr_caption_width) // 2, y),
        qr_caption,
        font=qr_caption_font,
        fill=MUTED,
    )
    y += 27
    qr_image = make_demo_link_qr(str(getattr(cfg, "QR_URL", "")))
    canvas.paste(
        qr_image,
        ((PAPER_WIDTH - qr_image.width) // 2, y),
    )
    y += qr_image.height + 12

    footer = "НЕ ПОДТВЕРЖДАЕТ ОПЛАТУ ИЛИ ПОКУПКУ"
    footer_font = load_font(18, bold=True)
    fw = text_width(draw, footer, footer_font)
    draw.text(((PAPER_WIDTH - fw) // 2, y), footer, font=footer_font, fill=MUTED)
    y += 31

    second_footer = f"{label} • НЕ ФИСКАЛЬНЫЙ ДОКУМЕНТ"
    sfw = text_width(draw, second_footer, small)
    draw.text(
        ((PAPER_WIDTH - sfw) // 2, y),
        second_footer,
        font=small,
        fill=MUTED,
    )
    y += 30

    if y + 18 > canvas.height:
        extended = Image.new("RGB", (PAPER_WIDTH, y + 18), PAPER)
        extended.paste(canvas, (0, 0))
        canvas = extended

    canvas = add_demo_watermark(canvas, label)
    canvas.save(output_path, format="PNG", optimize=True, dpi=(203, 203))
    return output_path
