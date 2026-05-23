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
- карта на Яндекс.Картах, геокодирование адресов и фолбэк-отрисовка маршрута прямыми отрезками;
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
  static/
    css/styles.css
    img/logo.svg
    js/app.js
  templates/
    app.html
    landing.html
    login.html
    profile.html
    register.html
  data/
    example_extended.csv
    example_simple.csv
    test_data.csv
  tests/
    test_csv_parser.py
    test_optimizer.py
  .env.example
  .gitignore
  readme.md_screenshot.png
  requirements.txt
  README.md
  run.py
```

На текущем этапе это монолитный MVP: backend-логика собрана в `app/main.py`, а frontend-логика — в `static/js/app.js`. Для учебного проекта это упростило запуск и отладку.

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
OFFICE_LATITUDE=47.227706
OFFICE_LONGITUDE=39.718894
```

`YANDEX_MAPS_API_KEY` можно оставить пустым, если карта не нужна. В этом случае расчёт маршрута продолжит работать, но геокодирование и визуализация на карте будут недоступны. Если файла `.env` нет вообще, приложение использует встроенный демонстрационный ключ из кода.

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
- `lateness_penalty = max(0, service_start_minutes - work_start) * 0.05`

Точки без координат или с невозможным окном попадают в `skipped`.

Важно: порядок посещения клиентов рассчитывает backend-алгоритм приложения. Яндекс.Карты не принимают решение, кого посещать первым; они используются только для геокодирования адресов и для отрисовки уже построенного маршрута.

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

- `app/main.py` — backend-монолит: конфиг, Pydantic-модели, авторизация, SQLite, парсинг CSV/XLSX, оптимизатор маршрута и все API endpoints.
- `static/js/app.js` — frontend-монолит: auth UI, работа с Яндекс.Картами, геокодирование, загрузка файлов, запуск оптимизации и отрисовка результатов.
- `templates/*.html` — пять HTML-страниц приложения: landing, planner, login, register, profile.
- `static/css/styles.css` — общие стили для всех страниц.
- `data/*.csv` — примеры входных файлов и тестовый датасет.
- `tests/*.py` — unit-тесты парсинга и оптимизатора.

## Авторизация и хранение данных

- Пользователи хранятся в таблице `users`, статистика — в таблице `user_stats`.
- Пароли не сохраняются в открытом виде: для каждого пользователя генерируется отдельная `salt`, после чего пароль хешируется через `PBKDF2-HMAC-SHA256`.
- После входа сервер выдаёт `JWT`-токен, который фронтенд отправляет в `Authorization: Bearer ...`.
- В базе сохраняется агрегированная статистика пользователя: число построенных маршрутов, число посещённых клиентов, суммарная дистанция и суммарное время. История каждого маршрута отдельно не хранится.

## Роль Яндекс.Карт

- Яндекс.Карты используются для загрузки карты на фронтенде.
- При отсутствии координат у клиента фронтенд может запросить геокодирование адреса через Yandex Maps API.
- После расчёта backend отдаёт последовательность точек, а фронтенд просит Яндекс построить красивую линию маршрута по дорогам.
- Если API маршрутизации недоступен, приложение рисует запасной вариант маршрута обычной ломаной линией между точками.
