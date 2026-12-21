# Order Mockup Bot

Telegram bot that generates an illustrative order slip as a PNG. It is not a fiscal receipt and does not prove payment or purchase.

## Reference image

Put your visual reference image in this folder and name it `reference_receipt.png`.

`receipt_generator.py` reads only the reference image's width/height ratio to choose a similar tall-paper format. It does **not** paste the receipt into the generated image, copy its printed text, or replace its identifiers. The generated order mockup is freshly drawn and permanently labeled as a sample.

## Windows setup

1. Install Python 3.10 or newer.
2. Open PowerShell in this folder.
3. Run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

4. Paste your Telegram bot token after `BOT_TOKEN=` and save `.env`.
5. Start:

```powershell
.\.venv\Scripts\python.exe bot.py
```

## Bot flow

- `/start` — help
- `/create` — start creating a mockup
- Enter amount
- Enter order number
- Choose current date/time or enter date/time manually (`DD.MM.YYYY HH:MM`)
- The bot sends a PNG
- `/cancel` — cancel the current process

Generated PNGs use a subdued gray “DEMO-MOCKUP” label. The QR code contains only a JSON description of the demo mockup; it is not a fiscal QR code or payment code.
