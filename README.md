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

3. Paste your Telegram bot token after `BOT_TOKEN=` and save `.env`.
4. Start:

```powershell
.\.venv\Scripts\python.exe bot.py
```

## Bot flow

- `/start` — show instructions
- `/create` — start a new demo mockup; the bot immediately asks for the amount
- Enter amount
- Enter order number
- Choose current date/time or enter date/time manually (`DD.MM.YYYY HH:MM`)
- The bot sends a PNG
- `/cancel` — cancel the current process

No reference image is requested or stored. The generated PNG is a standalone demo layout with a neutral gray label. It is not a fiscal receipt and does not prove payment or purchase. The QR code contains only demo metadata, not payment data.
