# truck_map_bot 🚛

Telegram-бот для прокладки маршрутов тяжёлых грузовиков (aiogram 3, PostgreSQL, OpenRouteService).

---

## Возможности

| Команда | Описание |
|---------|----------|
| `/start` | Первый запуск — одноразовая настройка параметров ТС |
| `/trip` | Построить маршрут с учётом груза |
| `/settings` | Изменить параметры ТС |
| `/cancel` | Отменить текущий диалог |

- Принимает точку на карте **или** текстовый адрес (геокодинг через ORS)
- Маршрут профиля **driving-hgv** с учётом высоты, массы, длины, ширины
- Возвращает: расстояние, время в пути, предупреждения об ограничениях, **GPX-файл**
- Whitelist до 5 Telegram ID через переменную окружения
- `/health` endpoint для UptimeRobot

---

## Деплой на Render (free tier)

### 1. Получи API-ключи

- **Telegram Bot Token** → [@BotFather](https://t.me/BotFather)
- **ORS API Key** → [openrouteservice.org](https://openrouteservice.org) → Dashboard → API Keys (бесплатный тариф: 2000 запросов/день)
- **PostgreSQL** → [neon.tech](https://neon.tech) или [supabase.com](https://supabase.com) — бесплатные тарифы

### 2. Создай сервис на Render

1. Зайди на [render.com](https://render.com) → New → Web Service
2. Подключи GitHub-репозиторий `truck_map_bot`
3. Настройки:
   - **Environment**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `python bot.py`
   - **Plan**: Free

### 3. Задай переменные окружения в Render

| Переменная | Описание |
|------------|----------|
| `BOT_TOKEN` | Токен бота от BotFather |
| `DATABASE_URL` | PostgreSQL DSN (например, от Neon: `postgresql://...?sslmode=require`) |
| `ORS_API_KEY` | API-ключ OpenRouteService |
| `WHITELIST` | Telegram ID через запятую (например: `123456789,987654321`) |
| `WEBHOOK_HOST` | URL сервиса на Render, например `https://truck-map-bot.onrender.com` |
| `WEBHOOK_SECRET` | Произвольная строка для защиты webhook (опционально) |

> `PORT` Render проставляет автоматически — не задавай вручную.

### 4. Настрой UptimeRobot (чтобы бот не засыпал)

Render Free спит после 15 минут бездействия. Чтобы этого не было:

1. Зарегистрируйся на [uptimerobot.com](https://uptimerobot.com)
2. New Monitor → HTTP(s)
3. URL: `https://your-app-name.onrender.com/health`
4. Интервал: каждые 5 минут

### 5. После деплоя

Бот сам регистрирует webhook при старте. Проверь в Telegram — отправь `/start`.

---

## Локальная разработка

```bash
cp .env.example .env
# заполни .env

python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python bot.py
```

> На локальной машине без публичного URL бот запустится, но webhook не зарегистрируется
> (так как `WEBHOOK_HOST` не задан). Для тестирования используй [ngrok](https://ngrok.com)
> или оставь `WEBHOOK_HOST` пустым и запусти в polling-режиме (требует доработки).

---

## Структура проекта

```
truck_map_bot/
├── bot.py              # точка входа, aiohttp-сервер
├── config.py           # переменные окружения
├── database.py         # asyncpg, создание таблиц
├── middleware.py       # whitelist middleware
├── states.py           # FSM-состояния
├── keyboards.py        # inline-клавиатуры
├── handlers/
│   ├── start.py        # /start, настройка ТС
│   ├── trip.py         # /trip, маршрут
│   └── settings.py     # /settings
├── services/
│   ├── ors.py          # ORS геокодинг + маршрут
│   └── gpx.py          # генерация GPX
├── requirements.txt
├── render.yaml
└── .env.example
```

---

## Параметры маршрутизации

Используется профиль `driving-hgv` OpenRouteService:
- **Высота** = введённая высота с грузом
- **Масса** = снаряжённая масса + масса груза
- **Длина** = длина тягача с прицепом
- **Ширина** = 2.55 м (стандарт EU, можно изменить через `/settings`)

> ❗ Дорожные знаки и актуальные ограничения имеют приоритет над данными бота.
