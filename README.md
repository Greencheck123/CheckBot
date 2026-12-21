# Order Mockup Bot

Telegram bot that generates an illustrative order-slip PNG. It is an original mockup for examples and testing, not a fiscal receipt and does not prove payment or purchase.

## Where is mockup_config.py?

The file is in the main project folder, directly beside `bot.py` and `receipt_generator.py`:

`order_mockup_bot_safe\mockup_config.py`

In PyCharm, open the Project panel on the left and refresh the project tree if the new file is not visible. You can also use **File → Open** and select `mockup_config.py` from the folder containing `bot.py`.

## Change the label instead of "ДЕМО-МАКЕТ"

Open `mockup_config.py` and edit this line:

```python
MOCKUP_LABEL = "УЧЕБНЫЙ ПРИМЕР"
```

You can use a clear label such as `"ОБРАЗЕЦ"`, `"УЧЕБНЫЙ ПРИМЕР"`, or `"ДЕМО-МАКЕТ"`. The same text is used in the top frame, diagonal watermark, image footer, and Telegram caption. To keep the image clearly identifiable as a sample, the program rejects labels that do not indicate an example or mockup.

Other editable text settings in the same file include:
- project title, subtitle, and contact line;
- document title and date/time/order-number labels;
- item name and description;
- quantity and total headings;
- extra text lines in `EXTRA_LINES`.

Save `mockup_config.py` and create the next image. Restart the bot after changing the file so the new settings are loaded.

The image will always retain a clear notice that it is not a fiscal receipt and does not confirm payment or purchase. The QR code contains demo metadata only, not payment data.

## Windows setup

Open PowerShell in the folder containing `bot.py`, then run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` and add your current Telegram bot token. Never commit `.env` to GitHub.

If HAPP-Xray is in use and aiogram cannot reach Telegram, add the local proxy URL shown in HAPP-Xray to `.env`, for example `TELEGRAM_PROXY=socks5://127.0.0.1:YOUR_SOCKS_PORT`. Use the actual listener type and port displayed by HAPP-Xray.

Start the bot:

```powershell
.\.venv\Scripts\python.exe bot.py
```

## Bot flow

- `/start` — show instructions
- `/create` — start a new mockup; the bot asks for the amount
- Enter amount and order number
- Choose current date/time or enter date/time manually (`DD.MM.YYYY HH:MM`)
- The bot sends a PNG
- `/cancel` — cancel the current process
