# Код підготовлено за допомогою ChatGPT як навчальний приклад.
# Перевірено офлайн; у BotFather не зареєстровано, у Telegram не запущено.
"""Навчальний приклад: Telegram-бот із триденним прогнозом погоди.

1. У Telegram відкрийте офіційний @BotFather, надішліть /newbot
   і виберіть назву та ім'я користувача бота. Токен не публікуйте.
2. Укажіть токен у змінній середовища TELEGRAM_BOT_TOKEN. Наприклад,
   у Bash можна ввести його без відображення на екрані:
      read -rs TELEGRAM_BOT_TOKEN; export TELEGRAM_BOT_TOKEN
   У тому ж терміналі запустіть файл через Python 3.10+:
      python weather_bot.py
   Після роботи приберіть його з середовища: unset TELEGRAM_BOT_TOKEN
3. У приватному чаті бота перевірте /start, /help, /weather Нова Одеса,
   /about та звичайний текст. Для запуску потрібен інтернет.
4. Для тестів без мережі: python -m unittest -v test_weather_bot

Сторонні пакети не потрібні. Бот працює через long polling; запускайте
один процес із цим токеном. У групах доступ до звичайних повідомлень
залежить від параметра Privacy Mode, тому приклад розрахований на приватний чат.

Документація:
https://core.telegram.org/bots/api
https://open-meteo.com/en/docs
https://open-meteo.com/en/docs/geocoding-api
"""

import json
import os
import re
from datetime import date
from time import sleep
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST = "https://api.open-meteo.com/v1/forecast"
DAILY = ("temperature_2m_min", "temperature_2m_max",
         "precipitation_probability_max", "wind_speed_10m_max")
HELP = ("Команди:\n"
        "/start — привітання\n"
        "/help — ця довідка\n"
        "/weather МІСТО — погода на три дні, включно із сьогодні\n"
        "/about — інформація про бота\n\n"
        "Наприклад: /weather Нова Одеса\n"
        "Інші текстові повідомлення бот повторює.")


class ServiceError(Exception):
    """Помилка сервісу без секретів чи адреси запиту в повідомленні."""


def get_json(url, params, *, post=False, timeout=12):
    if post:
        request = Request(
            url, data=json.dumps(params, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
    else:
        request = Request(f"{url}?{urlencode(params)}")
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except (URLError, OSError, ValueError) as error:
        # Не виводимо первинний виняток: адреса Telegram API містить токен.
        code = getattr(error, "code", None)
        raise ServiceError(f"HTTP {code}" if isinstance(code, int) else "мережева помилка") from None


def format_value(value, unit):
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return "немає даних"
    template = f"{value:g}".replace(".", ",")
    return f"{template}{unit}"


def weather(city, request_json=get_json):
    try:
        location_result = request_json(GEOCODING, {"name": city, "count": 1, "language": "uk",
                                                  "format": "json"})
        if location_result.get("error"):
            raise ServiceError()
        locations = location_result.get("results", [])
        if not locations:
            return f"Не знайшов місто «{city}». Перевірте написання."
        place = locations[0]
        result = request_json(FORECAST, {
            "latitude": place["latitude"], "longitude": place["longitude"],
            "daily": ",".join(DAILY), "forecast_days": 3, "timezone": "auto",
            "temperature_unit": "celsius", "wind_speed_unit": "kmh",
        })
        daily = result["daily"]
        day_names = ("пн", "вт", "ср", "чт", "пт", "сб", "нд")
        title = ", ".join(dict.fromkeys(filter(None, (place["name"], place.get("admin1"),
                                                    place.get("country")))))
        lines = [f"Прогноз на три дні: {title}"]
        for i in range(3):
            day = date.fromisoformat(daily["time"][i])
            low, high, rain, wind = (daily[key][i] for key in DAILY)
            lines += [
                "",
                f"{day:%d.%m} ({day_names[day.weekday()]})",
                f"Температура: мін. {format_value(low, ' °C')}, макс. {format_value(high, ' °C')}",
                f"Імовірність опадів: до {format_value(rain, '%')}" if rain is not None
                else "Імовірність опадів: немає даних",
                f"Вітер: до {format_value(wind, ' км/год')}" if wind is not None
                else "Вітер: немає даних",
            ]
        return "\n".join(lines + ["", "Джерело: Open-Meteo"])
    except (ServiceError, KeyError, IndexError, ValueError, TypeError, AttributeError):
        return "Не вдалося отримати прогноз. Спробуйте трохи пізніше."


def reply(text, request_json=get_json):
    words = text.split(maxsplit=1)
    command = words[0].lower().split("@", 1)[0] if words else ""
    if command == "/start":
        return "Вітаю! Я бот погоди. Спробуйте /weather Київ або /help."
    if command == "/help":
        return HELP
    if command == "/about":
        return "Навчальний бот на Python. Дані прогнозу: Open-Meteo."
    if command == "/weather":
        city = " ".join(words[1].split()) if len(words) > 1 else ""
        if not 2 <= len(city) <= 100:
            return "Вкажіть назву міста після команди: /weather Нова Одеса."
        return weather(city, request_json)
    return text  # Повертаємо текст без змін, включно з пробілами й переносами.


class TelegramBot:
    def __init__(self, token, request_json=get_json):
        if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", token):
            raise ValueError("Невірний формат токена Telegram.")
        self.base_url = f"https://api.telegram.org/bot{token}/"
        self.request_json = request_json
        self.offset = None

    def telegram(self, method, payload, timeout=12):
        response = self.request_json(self.base_url + method, payload,
                                     post=True, timeout=timeout)
        if not isinstance(response, dict) or not response.get("ok"):
            code = response.get("error_code") if isinstance(response, dict) else None
            raise ServiceError(f"Telegram {code}" if isinstance(code, int) else "помилка Telegram")
        return response["result"]

    def poll_once(self):
        payload = {"timeout": 25, "allowed_updates": ["message"]}
        if self.offset is not None:
            payload["offset"] = self.offset
        updates = self.telegram("getUpdates", payload, timeout=35)
        for update in sorted(updates, key=lambda item: item["update_id"]):
            uid = update["update_id"]
            if self.offset is not None and uid < self.offset:
                continue
            message = update.get("message", {})
            text = message.get("text")
            if isinstance(text, str) and text:
                self.telegram("sendMessage", {
                    "chat_id": message["chat"]["id"],
                    "text": reply(text, self.request_json),
                })
            self.offset = uid + 1  # Підтверджуємо лише оброблені повідомлення.


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("Задайте змінну середовища TELEGRAM_BOT_TOKEN і запустіть бота знову.")
        return
    try:
        bot = TelegramBot(token)
    except ValueError as error:
        print(error)
        return
    print("Бот запущено. Для зупинки натисніть Ctrl+C.")
    try:
        while True:
            try:
                bot.poll_once()
            except ServiceError as error:
                if str(error).endswith((" 401", " 404", " 409")):
                    print("Перевірте токен, наявність webhook та чи не запущено інший процес бота.")
                    return
                print("Помилка Telegram. Повторюю через 5 секунд.")
                sleep(5)
    except KeyboardInterrupt:
        print("\nБота зупинено.")


if __name__ == "__main__":
    main()
