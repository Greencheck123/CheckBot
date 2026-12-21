# Order Mockup Bot

Telegram bot that generates an illustrative order-slip PNG. It is an original demo mockup, not a fiscal receipt and does not prove payment or purchase.

## Windows setup

1. Open PowerShell in this folder.
2. Run \`py -m venv .venv\`.
3. Install dependencies with \`.\.venv\Scripts\python.exe -m pip install -r requirements.txt\`.
4. Copy \`.env.example\` to \`.env\` and add your current Telegram bot token. Never commit \`.env\` to GitHub.
5. Start with \`.\.venv\Scripts\python.exe bot.py\`.

If this computer uses HAPP-Xray and aiogram cannot reach Telegram, add the local proxy URL shown in HAPP-Xray to \`.env\`, for example \`TELEGRAM_PROXY=socks5://127.0.0.1:YOUR_SOCKS_PORT\`. Use the actual listener type and port displayed by HAPP-Xray.

## Editing the text on the image

Open \`mockup_config.py\` in PyCharm. Change the text between quotation marks and save the file. You do not need to edit \`receipt_generator.py\`.

You can edit:
- the demo project title, subtitle, and contact line;
- document, date, time, and order-number labels;
- the illustrative item title and description;
- quantity and total headings;
- the operation section title and note below the order number;
- extra lines in the \`EXTRA_LINES\` list.

Example: change \`ITEM_TITLE = "Демонстрационная позиция"\` to \`ITEM_TITLE = "Тестовая футболка"\`.

The top \`ДЕМО-МАКЕТ\` label, diagonal watermark, QR-code demo metadata, and no-payment disclaimer are permanent and cannot be disabled through the text settings. The image is not a fiscal receipt or proof of payment.

## Bot flow

- \`/start\` — show instructions
- \`/create\` — start a new demo mockup; the bot asks for the amount
- Enter amount and order number
- Choose current date/time or enter date/time manually (\`DD.MM.YYYY HH:MM\`)
- The bot sends a PNG
- \`/cancel\` — cancel the current process

The QR code contains demo metadata only, not payment data.
