# Order Mockup Bot

Бот создаёт оригинальный PNG-макет учебного заказа. Это не фискальный чек и не подтверждение оплаты или покупки.

## Где настраивать текст

Файл `mockup_config.py` лежит в той же папке, что и `bot.py` и `receipt_generator.py`:

`order_mockup_bot_safe\mockup_config.py`

В PyCharm открой слева панель **Project** и выбери `mockup_config.py`. Можно открыть его командой в терминале:

```powershell
notepad .\mockup_config.py
```

## Как менять надписи

Меняй текст между кавычками после нужной переменной и сохраняй файл. Перезапускать бота не нужно: файл перечитывается при создании каждого нового PNG.

Например:

```python
MOCKUP_LABEL_TEXT = "ЛЮБОЕ ТВОЁ СЛОВО"
PROJECT_TITLE = "МОЙ ЗАГОЛОВОК"
PROJECT_SUBTITLE = "Мой подзаголовок"
ITEM_TITLE = "Моё название"
ITEM_DESCRIPTION = "Моё описание"
ORDER_HINT = "Моя подпись"
```

В `MOCKUP_LABEL_TEXT` можно написать любое слово или короткую фразу длиной до 28 символов. К нему автоматически добавляется обязательная отметка `УЧЕБНЫЙ ПРИМЕР`. Поэтому, например, на изображении будет `ЛЮБОЕ ТВОЁ СЛОВО — УЧЕБНЫЙ ПРИМЕР`.

В том же файле можно менять заголовок, подзаголовок, контактную строку, названия разделов, подписи даты/времени/номера, описание позиции, количество, блок сведений демонстрации и строки списка `EXTRA_LINES`.

Предупреждения, что это не фискальный чек и не подтверждение оплаты, остаются неизменными.

## Обновление файлов

В PowerShell из папки проекта:

```powershell
$base='https://raw.githubusercontent.com/Greencheck123/CheckBot/master'
foreach($f in @('receipt_generator.py','mockup_config.py','README.md')) {
    Invoke-WebRequest -UseBasicParsing "$base/$f" -OutFile $f
}
.\.venv\Scripts\python.exe -m py_compile receipt_generator.py mockup_config.py
```

Секретный токен Telegram хранится только в локальном файле `.env`. Не загружай его в GitHub.
