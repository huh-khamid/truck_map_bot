# TruckMapBot — облачная версия

Telegram-бот для прокладки маршрутов грузовых автомобилей (HGV). Строит маршрут с учётом ограничений по высоте, весу, длине и ширине через OpenRouteService; предупреждает о паромах, грунтовых и платных дорогах; отдаёт GPX-файл.

**Ветка:** `cloud-version` · **Хостинг:** Render (free tier) · **БД:** Neon PostgreSQL

---

## Возможности

- Первоначальная настройка ТС (длина, снаряжённая масса, высота; ширина по умолчанию 2,55 м)
- `/trip` — маршрут по адресу, координатам `широта, долгота` или геолокации; кнопка «Как в прошлый раз»
- `/settings` — редактирование параметров ТС
- Предупреждения из ORS extra info: ограниченные дороги, паромы, грунтовые участки, платные дороги
- GPX-файл для OsmAnd, Sygic и других навигаторов
- Доступ ограничен списком до 5 Telegram ID (`ALLOWED_IDS`)

---

## Быстрый старт

### 1. Neon — бесплатная PostgreSQL

1. Зарегистрируйся на [neon.tech](https://neon.tech).
2. Создай проект → скопируй строку подключения вида:
   ```
   postgresql://user:pass@ep-xxx.neon.tech/neondb?sslmode=require&channel_binding=require
   ```
3. Вставь её в переменную `DATABASE_URL` (Render подхватит SSL автоматически).

### 2. OpenRouteService — API-ключ

1. Зарегистрируйся на [openrouteservice.org](https://openrouteservice.org/dev/#/signup).
2. Создай токен (бесплатный тир: 2000 запросов/день).
3. Скопируй в `ORS_API_KEY`.

### 3. Telegram — токен бота

1. Открой [@BotFather](https://t.me/BotFather) → `/newbot`.
2. Скопируй токен в `BOT_TOKEN`.
3. Своих пользователей добавь в `ALLOWED_IDS` (ID можно узнать через @userinfobot).

### 4. Render — деплой

1. Создай аккаунт на [render.com](https://render.com) и подключи GitHub.
2. **New → Web Service** → выбери репозиторий → ветка **cloud-version**.
3. Render автоматически подхватит `render.yaml`:
   - Build: `pip install -r requirements.txt`
   - Start: `python main.py`
   - Health check: `/health`
4. В разделе **Environment** добавь переменные:

   | Переменная | Значение |
   |---|---|
   | `BOT_TOKEN` | токен от BotFather |
   | `DATABASE_URL` | строка подключения Neon |
   | `ORS_API_KEY` | ключ ORS |
   | `ALLOWED_IDS` | список ID через запятую |
   | `WEBHOOK_HOST` | `https://your-app.onrender.com` |
   | `WEBHOOK_SECRET` | случайная строка 16–256 символов `[A-Za-z0-9_-]` |

5. После первого деплоя бот установит вебхук автоматически.

> **Генерация WEBHOOK_SECRET:**
> ```bash
> python -c "import secrets; print(secrets.token_urlsafe(32))"
> ```

### 5. UptimeRobot — keep-alive для Render free tier

Render усыпляет бесплатные сервисы через 15 минут бездействия. UptimeRobot будет их пинговать каждые 5 минут.

1. Зарегистрируйся на [uptimerobot.com](https://uptimerobot.com).
2. **Add New Monitor** → HTTP(s) → URL: `https://your-app.onrender.com/health`
3. Интервал: 5 минут.

---

## Локальный запуск

```bash
git clone https://github.com/huh-khamid/truck_map_bot.git -b cloud-version
cd truck_map_bot
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env   # заполни переменные
python main.py
```

Для локального запуска без публичного URL `WEBHOOK_HOST` можно не задавать — бот просто не зарегистрирует вебхук (логи предупредят).

---

## Переменные окружения

| Переменная | Обязательна | Описание |
|---|---|---|
| `BOT_TOKEN` | ✅ | Токен Telegram-бота |
| `DATABASE_URL` | ✅ | DSN PostgreSQL; принимает `postgres://` и `postgresql://` + `sslmode=require` |
| `ORS_API_KEY` | ✅ | Ключ OpenRouteService |
| `ALLOWED_IDS` | ✅ | 1–5 Telegram ID через запятую |
| `WEBHOOK_HOST` | — | Публичный URL сервиса (без `/`) |
| `WEBHOOK_SECRET` | — | 16–256 символов `[A-Za-z0-9_-]`; `/webhook` вернёт 401 без корректного заголовка |
| `ORS_BASE_URL` | — | Базовый URL ORS (по умолчанию `https://api.openrouteservice.org`) |
| `PORT` | — | Порт сервера (Render выставляет автоматически) |

---

## Тесты

```bash
pip install -r requirements-dev.txt

# Все тесты (DB-тесты пропустятся без локального Postgres)
pytest

# Только unit-тесты (без Postgres и без сети)
pytest tests/test_config.py tests/test_gpx.py

# DB-тесты с локальным Postgres
TEST_DATABASE_URL=postgresql://localhost/truckbot_test pytest tests/test_db.py

# Тесты вебхука и конверсации (с fake ORS)
pytest tests/test_webhook.py tests/test_conversation.py
```

---

## Структура пакета

```
truckbot/
  config.py       — конфигурация и валидация (все ошибки разом)
  database.py     — asyncpg, ленивый пул, retry при холодном старте Neon
  middleware.py   — проверка ALLOWED_IDS
  keyboards.py    — inline-кнопки
  states.py       — FSM-состояния
  handlers/
    start.py      — /start, /cancel, настройка ТС
    trip.py       — /trip, построение маршрута
    settings.py   — /settings
  services/
    ors.py        — клиент ORS (геокодинг + маршрут + extra_info)
    gpx.py        — генерация GPX
  app.py          — aiohttp-приложение, webhook, /health
main.py           — точка входа
```
