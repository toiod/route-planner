from __future__ import annotations

import base64
import hashlib
import hmac
import math
import os
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from io import BytesIO
from pathlib import Path
from typing import Iterator, Iterable, Literal

import jwt
import pandas as pd
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field, field_validator


BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
DATA_DIR = BASE_DIR / "data"
DEFAULT_YANDEX_MAPS_API_KEY = "aaabadf0-75bf-456f-9d5b-99fec4f040fa"


def load_env_file() -> None:
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def read_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def read_int(value: str | None, default: int) -> int:
    try:
        return int(value) if value is not None else default
    except (TypeError, ValueError):
        return default


load_env_file()

APP_NAME = os.getenv("APP_NAME", "Route Planner")
DEBUG = read_bool(os.getenv("DEBUG"), True)
SECRET_KEY = os.getenv("SECRET_KEY", "change-me")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./route_planner.db")
YANDEX_MAPS_API_KEY = os.getenv("YANDEX_MAPS_API_KEY", DEFAULT_YANDEX_MAPS_API_KEY).strip()
MAX_CLIENTS = read_int(os.getenv("MAX_CLIENTS"), 100)
DEFAULT_VISIT_DURATION = read_int(os.getenv("DEFAULT_VISIT_DURATION"), 30)
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
OFFICE_ADDRESS = os.getenv("OFFICE_ADDRESS", "г. Ростов-на-Дону, ул. Мильчакова, 10")
OFFICE_LATITUDE = float(os.getenv("OFFICE_LATITUDE", "47.2189"))
OFFICE_LONGITUDE = float(os.getenv("OFFICE_LONGITUDE", "39.6277"))


def get_database_path() -> Path:
    prefix = "sqlite:///"
    if DATABASE_URL.startswith(prefix):
        raw_path = DATABASE_URL[len(prefix):]
        path = Path(raw_path)
        if not path.is_absolute():
            path = (BASE_DIR / raw_path).resolve()
        return path
    return (BASE_DIR / "route_planner.db").resolve()


PriorityType = Literal["VIP", "Standart"]
bearer_scheme = HTTPBearer(auto_error=False)
ADDRESS_ALIASES = ["адрес", "адрес объекта", "address"]
LATITUDE_ALIASES = ["географическая широта", "широта", "latitude", "lat"]
LONGITUDE_ALIASES = ["географическая долгота", "долгота", "longitude", "lon", "lng"]
WORK_START_ALIASES = ["время начала рабочего дня", "work_start"]
WORK_END_ALIASES = ["время окончания рабочего дня", "work_end"]
LUNCH_START_ALIASES = ["время начала обеда", "lunch_start"]
LUNCH_END_ALIASES = ["время окончания обеда", "lunch_end"]
PRIORITY_ALIASES = ["уровень клиента", "priority"]
OBJECT_ID_ALIASES = ["номер объекта", "object_id", "id"]
PRIORITY_MAP = {
    "vip": "VIP",
    "вип": "VIP",
    "важный": "VIP",
    "standart": "Standart",
    "standard": "Standart",
    "обычный": "Standart",
    "regular": "Standart",
}
AVERAGE_SPEED_KMH = 30.0
MIN_TRAVEL_MINUTES = 5
PRIORITY_WEIGHTS = {"VIP": 100.0, "Standart": 30.0}


def ensure_hhmm(value: str) -> str:
    raw = value.strip()
    parts = raw.split(":")
    if len(parts) != 2:
        raise ValueError("Ожидается время в формате HH:MM")
    hours = int(parts[0])
    minutes = int(parts[1])
    if not (0 <= hours <= 23 and 0 <= minutes <= 59):
        raise ValueError("Некорректное время")
    return f"{hours:02d}:{minutes:02d}"


class UserRegister(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserPublic(BaseModel):
    id: int
    name: str
    email: EmailStr


class AuthResponse(BaseModel):
    success: bool = True
    access_token: str
    user: UserPublic


class StartLocation(BaseModel):
    latitude: float
    longitude: float
    address: str


class ClientRecord(BaseModel):
    id: int
    address: str
    latitude: float | None = None
    longitude: float | None = None
    work_start: str = "09:00"
    work_end: str = "18:00"
    lunch_start: str = "13:00"
    lunch_end: str = "14:00"
    priority: PriorityType = "Standart"

    @field_validator("work_start", "work_end", "lunch_start", "lunch_end")
    @classmethod
    def validate_time(cls, value: str) -> str:
        return ensure_hhmm(value)


class UploadResponse(BaseModel):
    success: bool = True
    clients: list[ClientRecord]
    warnings: list[str] = Field(default_factory=list)


class RouteRequest(BaseModel):
    clients: list[ClientRecord]
    start_time: str = "09:00"
    visit_duration: int = Field(default=30, ge=5, le=240)
    start_location: StartLocation | None = None

    @field_validator("start_time")
    @classmethod
    def validate_start_time(cls, value: str) -> str:
        return ensure_hhmm(value)


class RouteStop(BaseModel):
    order: int
    client: ClientRecord
    arrival_time: str
    departure_time: str
    travel_time_from_previous: int
    distance_from_previous: float


class SkippedClient(BaseModel):
    client: ClientRecord
    reason: str


class RouteSummary(BaseModel):
    total_distance: float
    total_time: int
    total_clients: int
    visited_clients: int
    skipped_clients: int


class OptimizeRouteResponse(BaseModel):
    success: bool = True
    route: list[RouteStop]
    summary: RouteSummary
    skipped: list[SkippedClient] = Field(default_factory=list)


class UserStats(BaseModel):
    routes_built: int = 0
    total_clients_visited: int = 0
    total_distance: float = 0.0
    total_time: int = 0


class RouteStatsPayload(BaseModel):
    summary: RouteSummary


@dataclass
class CandidateEvaluation:
    client: ClientRecord
    distance_km: float
    travel_minutes: int
    arrival_minutes: int
    service_start_minutes: int
    departure_minutes: int
    wait_minutes: int
    score: float


def ensure_database_directory() -> None:
    get_database_path().parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    ensure_database_directory()
    connection = sqlite3.connect(get_database_path())
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def init_db() -> None:
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS user_stats (
                user_id INTEGER PRIMARY KEY,
                routes_built INTEGER NOT NULL DEFAULT 0,
                total_clients_visited INTEGER NOT NULL DEFAULT 0,
                total_distance REAL NOT NULL DEFAULT 0,
                total_time INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )


def hash_password(password: str, salt: bytes) -> str:
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
    return base64.b64encode(derived).decode("utf-8")


def generate_password_bundle(password: str) -> tuple[str, str]:
    salt = os.urandom(16)
    return hash_password(password, salt), base64.b64encode(salt).decode("utf-8")


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    salt_bytes = base64.b64decode(salt.encode("utf-8"))
    candidate_hash = hash_password(password, salt_bytes)
    return hmac.compare_digest(candidate_hash, password_hash)


def row_to_user(row) -> UserPublic:
    return UserPublic(id=row["id"], name=row["name"], email=row["email"])


def get_user_by_email(email: str) -> UserPublic | None:
    with get_connection() as connection:
        row = connection.execute(
            "SELECT id, name, email FROM users WHERE lower(email) = lower(?)",
            (email,),
        ).fetchone()
    return row_to_user(row) if row else None


def get_user_by_id(user_id: int) -> UserPublic | None:
    with get_connection() as connection:
        row = connection.execute(
            "SELECT id, name, email FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    return row_to_user(row) if row else None


def ensure_user_stats_row(user_id: int) -> None:
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO user_stats (user_id, routes_built, total_clients_visited, total_distance, total_time, updated_at)
            VALUES (?, 0, 0, 0, 0, ?)
            ON CONFLICT(user_id) DO NOTHING
            """,
            (user_id, utc_now_iso()),
        )


def register_user(payload: UserRegister) -> UserPublic:
    if get_user_by_email(payload.email):
        raise HTTPException(status_code=400, detail="Пользователь с таким email уже существует.")

    password_hash, salt = generate_password_bundle(payload.password)
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO users (name, email, password_hash, salt, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (payload.name.strip(), payload.email.lower(), password_hash, salt, utc_now_iso()),
        )
        user_id = int(cursor.lastrowid)

    ensure_user_stats_row(user_id)
    return UserPublic(id=user_id, name=payload.name.strip(), email=payload.email.lower())


def authenticate_user(payload: UserLogin) -> UserPublic:
    with get_connection() as connection:
        row = connection.execute(
            "SELECT id, name, email, password_hash, salt FROM users WHERE lower(email) = lower(?)",
            (payload.email,),
        ).fetchone()

    if not row or not verify_password(payload.password, row["password_hash"], row["salt"]):
        raise HTTPException(status_code=401, detail="Неверный email или пароль.")
    return row_to_user(row)


def create_access_token(user: UserPublic, expires_in_minutes: int = 24 * 60) -> str:
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "name": user.name,
        "exp": datetime.now(UTC) + timedelta(minutes=expires_in_minutes),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")


def decode_access_token(token: str) -> UserPublic:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Сессия недействительна. Войдите снова.") from None

    user = get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=401, detail="Пользователь не найден.")
    return user


def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> UserPublic:
    if not credentials:
        raise HTTPException(status_code=401, detail="Требуется авторизация.")
    return decode_access_token(credentials.credentials)


def get_current_user_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> UserPublic | None:
    if not credentials:
        return None
    try:
        return decode_access_token(credentials.credentials)
    except HTTPException:
        return None


def get_user_stats(user_id: int) -> UserStats:
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT routes_built, total_clients_visited, total_distance, total_time
            FROM user_stats
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()

    if not row:
        return UserStats()

    return UserStats(
        routes_built=row["routes_built"],
        total_clients_visited=row["total_clients_visited"],
        total_distance=round(row["total_distance"], 1),
        total_time=row["total_time"],
    )


def update_route_stats(user_id: int, summary: RouteSummary) -> UserStats:
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO user_stats (user_id, routes_built, total_clients_visited, total_distance, total_time, updated_at)
            VALUES (?, 1, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                routes_built = routes_built + 1,
                total_clients_visited = total_clients_visited + excluded.total_clients_visited,
                total_distance = total_distance + excluded.total_distance,
                total_time = total_time + excluded.total_time,
                updated_at = excluded.updated_at
            """,
            (user_id, summary.visited_clients, summary.total_distance, summary.total_time, utc_now_iso()),
        )
    return get_user_stats(user_id)


def normalized(text: str) -> str:
    return " ".join(str(text).strip().lower().split())


def find_column(columns: Iterable[str], aliases: list[str], contains: list[str] | None = None) -> str | None:
    contains = contains or aliases
    normalized_columns = {column: normalized(column) for column in columns}

    for alias in aliases:
        normalized_alias = normalized(alias)
        for column, normalized_column in normalized_columns.items():
            if normalized_column == normalized_alias:
                return column

    for column, normalized_column in normalized_columns.items():
        if any(token in normalized_column for token in contains):
            return column
    return None


def coerce_float(value) -> float | None:
    if value is None or pd.isna(value):
        return None
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None


def coerce_time(value, default: str) -> str:
    if value is None or pd.isna(value):
        return default
    if isinstance(value, time):
        return value.strftime("%H:%M")
    if isinstance(value, pd.Timestamp):
        return value.strftime("%H:%M")
    if isinstance(value, (int, float)) and 0 <= float(value) < 1:
        total_minutes = round(float(value) * 24 * 60)
        hours, minutes = divmod(total_minutes, 60)
        return f"{hours % 24:02d}:{minutes:02d}"

    raw = str(value).strip().replace(".", ":")
    if not raw:
        return default

    if ":" in raw:
        parts = raw.split(":")
        if len(parts) >= 2:
            try:
                hours = int(parts[0])
                minutes = int(parts[1])
                if 0 <= hours <= 23 and 0 <= minutes <= 59:
                    return f"{hours:02d}:{minutes:02d}"
            except ValueError:
                pass

    return default


def coerce_priority(value) -> str:
    if value is None or pd.isna(value):
        return "Standart"
    return PRIORITY_MAP.get(normalized(str(value)), "Standart")


def read_dataframe(content: bytes, filename: str) -> pd.DataFrame:
    suffix = Path(filename).suffix.lower()
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(BytesIO(content), engine="openpyxl")
    if suffix != ".csv":
        raise ValueError("Поддерживаются только файлы CSV и XLSX.")

    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "utf-8", "cp1251", "latin1"):
        try:
            return pd.read_csv(BytesIO(content), encoding=encoding)
        except UnicodeDecodeError as error:
            last_error = error
    raise ValueError("Не удалось определить кодировку CSV файла.") from last_error


def parse_uploaded_file(content: bytes, filename: str, max_clients: int = 100) -> tuple[list[ClientRecord], list[str]]:
    dataframe = read_dataframe(content, filename)
    if dataframe.empty:
        raise ValueError("Файл пуст. Загрузите CSV или XLSX с адресами клиентов.")

    address_column = find_column(dataframe.columns, ADDRESS_ALIASES, ["адрес", "address"])
    if not address_column:
        raise ValueError("Не найдена колонка с адресами. Используйте 'Адрес', 'Адрес объекта' или 'Address'.")

    latitude_column = find_column(dataframe.columns, LATITUDE_ALIASES)
    longitude_column = find_column(dataframe.columns, LONGITUDE_ALIASES)
    work_start_column = find_column(dataframe.columns, WORK_START_ALIASES)
    work_end_column = find_column(dataframe.columns, WORK_END_ALIASES)
    lunch_start_column = find_column(dataframe.columns, LUNCH_START_ALIASES)
    lunch_end_column = find_column(dataframe.columns, LUNCH_END_ALIASES)
    priority_column = find_column(dataframe.columns, PRIORITY_ALIASES)
    object_id_column = find_column(dataframe.columns, OBJECT_ID_ALIASES)

    clients: list[ClientRecord] = []
    warnings: list[str] = []

    for row_number, (_, row) in enumerate(dataframe.iterrows(), start=2):
        if len(clients) >= max_clients:
            warnings.append(f"В файле больше {max_clients} клиентов. Остальные строки пропущены.")
            break

        raw_address = row.get(address_column)
        address = "" if pd.isna(raw_address) else str(raw_address).strip()
        if not address:
            warnings.append(f"Строка {row_number}: пустой адрес пропущен.")
            continue

        latitude = coerce_float(row.get(latitude_column)) if latitude_column else None
        longitude = coerce_float(row.get(longitude_column)) if longitude_column else None
        if (latitude is None) ^ (longitude is None):
            warnings.append(f"Строка {row_number}: координаты неполные, адрес '{address}' будет требовать геокодирования.")

        try:
            client_id = int(row.get(object_id_column)) if object_id_column and not pd.isna(row.get(object_id_column)) else len(clients) + 1
        except (TypeError, ValueError):
            client_id = len(clients) + 1
            warnings.append(f"Строка {row_number}: не удалось прочитать идентификатор, присвоен {client_id}.")

        clients.append(
            ClientRecord(
                id=client_id,
                address=address,
                latitude=latitude,
                longitude=longitude,
                work_start=coerce_time(row.get(work_start_column), "09:00") if work_start_column else "09:00",
                work_end=coerce_time(row.get(work_end_column), "18:00") if work_end_column else "18:00",
                lunch_start=coerce_time(row.get(lunch_start_column), "13:00") if lunch_start_column else "13:00",
                lunch_end=coerce_time(row.get(lunch_end_column), "14:00") if lunch_end_column else "14:00",
                priority=coerce_priority(row.get(priority_column)) if priority_column else "Standart",
            )
        )

    if not clients:
        raise ValueError("Не удалось обработать ни одной строки с адресами.")

    return clients, warnings


def hhmm_to_minutes(value: str) -> int:
    hours, minutes = map(int, value.split(":"))
    return hours * 60 + minutes


def minutes_to_hhmm(value: int) -> str:
    hours, minutes = divmod(max(0, value), 60)
    return f"{hours % 24:02d}:{minutes:02d}"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius_km = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return radius_km * c


def estimate_travel_minutes(distance_km: float) -> int:
    return max(MIN_TRAVEL_MINUTES, math.ceil((distance_km / AVERAGE_SPEED_KMH) * 60))


def evaluate_candidate(
    client: ClientRecord,
    current_lat: float,
    current_lon: float,
    current_time_minutes: int,
    visit_duration: int,
) -> tuple[CandidateEvaluation | None, str | None]:
    if client.latitude is None or client.longitude is None:
        return None, "Нет координат для построения маршрута."

    distance_km = haversine_km(current_lat, current_lon, client.latitude, client.longitude)
    travel_minutes = estimate_travel_minutes(distance_km)
    arrival_minutes = current_time_minutes + travel_minutes

    work_start = hhmm_to_minutes(client.work_start)
    work_end = hhmm_to_minutes(client.work_end)
    lunch_start = hhmm_to_minutes(client.lunch_start)
    lunch_end = hhmm_to_minutes(client.lunch_end)

    service_start_minutes = arrival_minutes
    if service_start_minutes < work_start:
        service_start_minutes = work_start
    if lunch_start <= service_start_minutes < lunch_end:
        service_start_minutes = lunch_end

    wait_minutes = max(0, service_start_minutes - arrival_minutes)
    if service_start_minutes >= work_end:
        return None, "Приезд позже окончания рабочего дня."
    if service_start_minutes + visit_duration > work_end:
        return None, "Визит не помещается в рабочее окно."

    departure_minutes = service_start_minutes + visit_duration
    priority_weight = PRIORITY_WEIGHTS.get(client.priority, PRIORITY_WEIGHTS["Standart"])
    distance_penalty = distance_km * 2.0
    waiting_penalty = wait_minutes * 0.2
    lateness_penalty = max(0, service_start_minutes - work_start) * 0.05

    return (
        CandidateEvaluation(
            client=client,
            distance_km=distance_km,
            travel_minutes=travel_minutes,
            arrival_minutes=arrival_minutes,
            service_start_minutes=service_start_minutes,
            departure_minutes=departure_minutes,
            wait_minutes=wait_minutes,
            score=priority_weight - distance_penalty - waiting_penalty - lateness_penalty,
        ),
        None,
    )


def default_start_location(clients: list[ClientRecord]) -> StartLocation:
    valid_points = [client for client in clients if client.latitude is not None and client.longitude is not None]
    if not valid_points:
        raise ValueError("Нет ни одной точки с координатами. Укажите старт вручную или загрузите координаты.")
    avg_lat = sum(client.latitude for client in valid_points if client.latitude is not None) / len(valid_points)
    avg_lon = sum(client.longitude for client in valid_points if client.longitude is not None) / len(valid_points)
    return StartLocation(latitude=avg_lat, longitude=avg_lon, address="Центр выборки")


def optimize_route(
    clients: list[ClientRecord],
    start_time: str,
    visit_duration: int,
    start_location: StartLocation | None = None,
) -> tuple[list[RouteStop], list[SkippedClient], RouteSummary]:
    if not clients:
        raise ValueError("Список клиентов пуст.")

    current_start = start_location or default_start_location(clients)
    remaining = list(clients)
    route: list[RouteStop] = []
    skipped: list[SkippedClient] = []
    current_time_minutes = hhmm_to_minutes(start_time)
    current_lat = current_start.latitude
    current_lon = current_start.longitude

    while remaining:
        feasible: list[CandidateEvaluation] = []
        infeasible: list[tuple[ClientRecord, str]] = []

        for client in remaining:
            evaluation, reason = evaluate_candidate(client, current_lat, current_lon, current_time_minutes, visit_duration)
            if evaluation:
                feasible.append(evaluation)
            else:
                infeasible.append((client, reason or "Недоступно для визита."))

        if not feasible:
            skipped.extend(SkippedClient(client=client, reason=reason) for client, reason in infeasible)
            break

        feasible.sort(key=lambda item: (-item.score, item.distance_km, item.wait_minutes, item.client.id))
        chosen = feasible[0]

        route.append(
            RouteStop(
                order=len(route) + 1,
                client=chosen.client,
                arrival_time=minutes_to_hhmm(chosen.service_start_minutes),
                departure_time=minutes_to_hhmm(chosen.departure_minutes),
                travel_time_from_previous=chosen.travel_minutes,
                distance_from_previous=round(chosen.distance_km, 1),
            )
        )

        current_time_minutes = chosen.departure_minutes
        current_lat = chosen.client.latitude if chosen.client.latitude is not None else current_lat
        current_lon = chosen.client.longitude if chosen.client.longitude is not None else current_lon
        remaining = [client for client in remaining if client.id != chosen.client.id]

    total_distance = round(sum(stop.distance_from_previous for stop in route), 1)
    total_time = hhmm_to_minutes(route[-1].departure_time) - hhmm_to_minutes(start_time) if route else 0
    summary = RouteSummary(
        total_distance=total_distance,
        total_time=total_time,
        total_clients=len(clients),
        visited_clients=len(route),
        skipped_clients=len(skipped),
    )
    return route, skipped, summary


def frontend_map_config() -> dict:
    return {
        "map_enabled": bool(YANDEX_MAPS_API_KEY),
        "yandex_maps_api_key": YANDEX_MAPS_API_KEY,
        "office_location": {
            "latitude": OFFICE_LATITUDE,
            "longitude": OFFICE_LONGITUDE,
            "address": OFFICE_ADDRESS,
        },
    }


def html_page(filename: str) -> FileResponse:
    return FileResponse(TEMPLATES_DIR / filename)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title=APP_NAME, debug=DEBUG, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def landing_page() -> FileResponse:
    return html_page("landing.html")


@app.get("/app")
def application_page() -> FileResponse:
    return html_page("app.html")


@app.get("/login")
def login_page() -> FileResponse:
    return html_page("login.html")


@app.get("/register")
def register_page() -> FileResponse:
    return html_page("register.html")


@app.get("/profile")
def profile_page() -> FileResponse:
    return html_page("profile.html")


@app.get("/api/config")
def application_config() -> dict:
    return {
        "app_name": APP_NAME,
        "debug": DEBUG,
        "max_clients": MAX_CLIENTS,
        "default_visit_duration": DEFAULT_VISIT_DURATION,
        **frontend_map_config(),
    }


@app.post("/api/auth/register", response_model=AuthResponse)
def register(payload: UserRegister) -> AuthResponse:
    user = register_user(payload)
    return AuthResponse(access_token=create_access_token(user), user=user)


@app.post("/api/auth/login", response_model=AuthResponse)
def login(payload: UserLogin) -> AuthResponse:
    user = authenticate_user(payload)
    return AuthResponse(access_token=create_access_token(user), user=user)


@app.get("/api/auth/me")
def me(current_user: UserPublic = Depends(get_current_user)) -> dict:
    return {"success": True, "user": current_user.model_dump()}


@app.get("/api/stats/me")
def my_stats(current_user: UserPublic = Depends(get_current_user)) -> dict:
    return {"success": True, "stats": get_user_stats(current_user.id).model_dump()}


@app.post("/api/upload", response_model=UploadResponse)
async def upload_clients(file: UploadFile = File(...)) -> UploadResponse:
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Файл не выбран.")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Файл пуст.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Файл больше 5MB.")

    try:
        clients, warnings = parse_uploaded_file(content, file.filename, MAX_CLIENTS)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error

    return UploadResponse(clients=clients, warnings=warnings)


@app.post("/api/optimize-route", response_model=OptimizeRouteResponse)
def build_route(payload: RouteRequest) -> OptimizeRouteResponse:
    if not payload.clients:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Сначала загрузите хотя бы одного клиента.")
    if len(payload.clients) > MAX_CLIENTS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Допустимо не более {MAX_CLIENTS} клиентов в одном расчёте.")

    try:
        route, skipped, summary = optimize_route(payload.clients, payload.start_time, payload.visit_duration, payload.start_location)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error

    return OptimizeRouteResponse(route=route, summary=summary, skipped=skipped)


@app.get("/api/test-data")
def test_data() -> dict:
    file_path = DATA_DIR / "test_data.csv"
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Тестовые данные не найдены.")

    clients, warnings = parse_uploaded_file(file_path.read_bytes(), file_path.name, MAX_CLIENTS)
    return {"success": True, "clients": [client.model_dump() for client in clients[:12]], "warnings": warnings}


@app.get("/api/examples/{example_name}")
def download_example(example_name: str) -> FileResponse:
    allowed = {
        "simple": DATA_DIR / "example_simple.csv",
        "extended": DATA_DIR / "example_extended.csv",
    }
    if example_name not in allowed:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Пример файла не найден.")

    file_path = allowed[example_name]
    return FileResponse(file_path, filename=file_path.name)


@app.post("/api/stats/route")
def save_route_stats(
    payload: RouteStatsPayload,
    current_user: UserPublic | None = Depends(get_current_user_optional),
) -> dict:
    if not current_user:
        return {"success": True, "saved": False, "message": "Гостевой режим: статистика не сохранена."}
    return {"success": True, "saved": True, "stats": update_route_stats(current_user.id, payload.summary).model_dump()}
