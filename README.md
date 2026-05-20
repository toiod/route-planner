# Система планирования маршрутов

Веб-приложение для оптимизации выездов к клиентам в Ростове-на-Дону. Пользователь загружает CSV/XLSX, выбирает старт маршрута, задаёт рабочее время и получает детерминированный маршрут с картой, списком остановок, итоговой дистанцией и эффективностью.

## Скриншот

![Скриншот](readme.md_screenshot.png)

## Что умеет проект

- загрузка CSV/XLSX с адресами клиентов;
- поддержка гибких названий колонок;
- работа с координатами, окнами работы, обедом и приоритетом `VIP/Standart`;
- guest-режим без авторизации;
- регистрация и вход с JWT;
- сохранение пользовательской статистики в SQLite;
- карта на Яндекс.Картах с фолбэком, если API-ключ не задан;
- детерминированный greedy-алгоритм без случайностей.

## Стек

- Python 3.11+
- FastAPI
- Pydantic
- Pandas / NumPy
- SQLite
- HTML / CSS / JavaScript
- Яндекс.Карты JS API

## Структура

```text
route-planner/
  app/
    __init__.py
    main.py
    config.py
    models.py
    auth.py
    database.py
    route_optimizer.py
    csv_parser.py
    geocoding.py
    stats.py
  static/
    css/styles.css
    js/app.js
    js/auth.js
    js/map.js
    img/logo.svg
  templates/
    landing.html
    app.html
    login.html
    register.html
    profile.html
  data/
    example_simple.csv
    example_extended.csv
    test_data.csv
  tests/
    test_csv_parser.py
    test_optimizer.py
  .env.example
  .gitignore
  requirements.txt
  README.md
  run.py
```

## Установка

```bash
cd route-planner
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Запуск

### Через uvicorn

```bash
uvicorn app.main:app --reload
```

### Через run.py

```bash
python run.py
```

Приложение будет доступно по адресу `http://127.0.0.1:8000`.

## Переменные окружения

Скопируйте `.env.example` в `.env` и задайте значения:

```env
APP_NAME=Route Planner
DEBUG=true
SECRET_KEY=change-me
DATABASE_URL=sqlite:///./route_planner.db
YANDEX_MAPS_API_KEY=
MAX_CLIENTS=100
DEFAULT_VISIT_DURATION=30
OFFICE_ADDRESS=г. Ростов-на-Дону, ул. Мильчакова, 10
OFFICE_LATITUDE=47.2189
OFFICE_LONGITUDE=39.6277
```

`YANDEX_MAPS_API_KEY` необязателен. В проект уже подставлен дефолтный ключ из исходного учебного проекта, так что карта запускается сразу. Если захочешь заменить ключ, просто положи своё значение в `.env`.

## Формат CSV/XLSX

Обязательная колонка:

- `Адрес`
- `Адрес объекта`
- `Address`
- `address`
- любая колонка, содержащая `адрес` или `address`

Опциональные колонки:

- `Номер объекта`
- `Географическая широта` / `Широта` / `Latitude` / `lat`
- `Географическая долгота` / `Долгота` / `Longitude` / `lon` / `lng`
- `Время начала рабочего дня` / `work_start`
- `Время окончания рабочего дня` / `work_end`
- `Время начала обеда` / `lunch_start`
- `Время окончания обеда` / `lunch_end`
- `Уровень клиента` / `priority`

Значения по умолчанию:

- `work_start = 09:00`
- `work_end = 18:00`
- `lunch_start = 13:00`
- `lunch_end = 14:00`
- `priority = Standart`

## Алгоритм маршрутизации

Алгоритм детерминированный:

1. считает расстояния по Haversine;
2. оценивает время в пути по скорости `30 км/ч`, минимум `5 минут`;
3. уважает рабочие окна и обед;
4. на каждом шаге оценивает кандидатов по score:

```text
score = priority_weight - distance_penalty - waiting_penalty - lateness_penalty
```

Параметры:

- `VIP = +100`
- `Standart = +30`
- `distance_penalty = distance_km * 2`
- `waiting_penalty = wait_minutes * 0.2`
- `lateness_penalty = max(0, arrival_after_work_start) * 0.05`

Точки без координат или с невозможным окном попадают в `skipped`.

## Реализованные страницы

- `/` — landing page
- `/app` — основное приложение
- `/login` — вход
- `/register` — регистрация
- `/profile` — профиль и статистика

## API endpoints

### Auth

- `POST /api/auth/register`
- `POST /api/auth/login`
- `GET /api/auth/me`

### Routing

- `POST /api/upload`
- `POST /api/optimize-route`
- `GET /api/test-data`
- `POST /api/stats/route`
- `GET /api/stats/me`

### Service

- `GET /api/config`
- `GET /api/examples/simple`
- `GET /api/examples/extended`

## Тесты

```bash
python -m unittest discover -s tests
```

Покрыты:

- базовый парсинг CSV/XLSX;
- нормализация приоритетов и значений по умолчанию;
- детерминированное поведение оптимизатора;
- обработка пропущенных точек.

## Архитектура

- `app/main.py` — FastAPI приложение и эндпоинты;
- `app/csv_parser.py` — чтение и нормализация CSV/XLSX;
- `app/route_optimizer.py` — расчёт маршрута и summary;
- `app/auth.py` / `app/database.py` / `app/stats.py` — авторизация, SQLite и статистика;
- `static/js/map.js` — работа с Яндекс.Картами и геокодированием;
- `static/js/app.js` — сценарии основного экрана;
- `static/js/auth.js` — JWT, профиль и auth UI.