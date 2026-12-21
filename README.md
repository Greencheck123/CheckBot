# Order Mockup Bot

Telegram bot that generates an illustrative order slip as a PNG. It is not a fiscal receipt and does not prove payment or purchase.

## Windows setup

1. Open PowerShell in this folder.
2. Run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

3. Put your current Telegram bot token after `BOT_TOKEN=` in `.env`. Do not commit `.env` to GitHub.
4. If this computer uses HAPP-Xray and aiogram cannot reach Telegram, add the local proxy URL shown in HAPP-Xray:

```dotenv
TELEGRAM_PROXY=socks5://127.0.0.1:YOUR_SOCKS_PORT
```

Use the actual listener type and port displayed by HAPP-Xray. Supported proxy types are HTTP CONNECT and SOCKS4/4a/5. Leave the setting empty when the Windows network route works for Python.

5. Start:

```powershell
.\.venv\Scripts\python.exe bot.py
```

## Network diagnosis

Stop all running copies of the bot, then run:

```powershell
.\.venv\Scripts\python.exe test_telegram_connection.py
```

The test uses the same aiogram HTTP session and the same proxy-selection logic as the bot. It checks both `getMe` and a short `getUpdates` long poll. Do not send anyone your `.env` file or bot token.

## Bot flow

- `/start` — show instructions
- `/create` — start a new demo mockup; the bot immediately asks for the amount
- Enter amount
- Enter order number
- Choose current date/time or enter date/time manually (`DD.MM.YYYY HH:MM`)
- The bot sends a PNG
- `/cancel` — cancel the current process

No reference image is requested or stored. The generated PNG is a standalone demo layout with a neutral gray label. It is not a fiscal receipt and does not prove payment or purchase. The QR code contains only demo metadata, not payment data.
