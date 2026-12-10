"""Консольная утилита для проверки методов объединённого ядра Journal Desktop."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Awaitable, Callable
from datetime import date as dt_date
from pathlib import Path
from typing import Any

# Allow running `python cli.py` without editable install.
_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from api import endpoints
from api.client import JournalApiClient
from api.exceptions import JournalApiError
from core.config import settings
from storage.secrets import SecretStorage

EndpointCaller = Callable[[JournalApiClient, str], Awaitable[Any]]
EndpointSpec = tuple[str, EndpointCaller, str, str, str]


ENDPOINTS: list[EndpointSpec] = [
    (
        "get_user_info",
        lambda c, _: c.get_user_info(),
        "GET",
        f"{settings.api_base_url}{endpoints.USER_INFO}",
        "Информация о студенте",
    ),
    (
        "get_schedule",
        lambda c, target_date: c.get_schedule(target_date),
        "GET",
        f"{settings.api_base_url}{endpoints.SCHEDULE_BY_DATE}?date_filter={{date}}",
        "Расписание на дату (YYYY-MM-DD)",
    ),
    (
        "get_student_visits_info",
        lambda c, _: c.get_student_visits(),
        "GET",
        f"{settings.api_base_url}{endpoints.STUDENT_VISITS}",
        "Посещения и оценки",
    ),
    (
        "get_metric_grade_info",
        lambda c, _: c.get_metric_grade(),
        "GET",
        f"{settings.api_base_url}{endpoints.METRIC_GRADE}",
        "Средний балл",
    ),
    (
        "get_metric_attendance_info",
        lambda c, _: c.get_metric_attendance(),
        "GET",
        f"{settings.api_base_url}{endpoints.METRIC_ATTENDANCE}",
        "Процент посещаемости",
    ),
    (
        "get_evaluation_lessons",
        lambda c, _: c.get_evaluation_lessons(),
        "GET",
        f"{settings.api_base_url}{endpoints.EVALUATION_LESSONS_LIST}",
        "Пары, которые нужно оценить",
    ),
    (
        "get_feedback_info",
        lambda c, _: c.get_feedback_info(),
        "GET",
        f"{settings.api_base_url}{endpoints.FEEDBACK_LIST}",
        "Отзывы преподавателей",
    ),
    (
        "get_rating_group_info",
        lambda c, _: c.get_rating_group(),
        "GET",
        f"{settings.api_base_url}{endpoints.RATING_GROUP}",
        "Рейтинг группы",
    ),
    (
        "get_rating_stream_info",
        lambda c, _: c.get_rating_stream(),
        "GET",
        f"{settings.api_base_url}{endpoints.RATING_STREAM}",
        "Рейтинг потока",
    ),
    (
        "get_homeworks_list",
        lambda c, _: c.get_homeworks_list(page=1),
        "GET",
        f"{settings.api_base_url}{endpoints.HOMEWORK_LIST}?page=1",
        "Список домашних заданий (страница 1)",
    ),
]


def print_methods_table() -> None:
    """Выводит таблицу доступных методов, HTTP-методов и целевых URL."""
    print("\n=== Методы Journal Desktop API и целевые URL ===")
    print(f"AUTH: login(username, password, app_key) -> POST {settings.api_base_url}{endpoints.AUTH_LOGIN}")
    print("-" * 90)
    for idx, (name, _, http_method, url, desc) in enumerate(ENDPOINTS, start=1):
        print(f"{idx:>2}. {name:<28} {http_method:<4} {url}")
        print(f"    {desc}")
    print("-" * 90)


async def resolve_token(client: JournalApiClient, secrets: SecretStorage, profile: str) -> str | None:
    """Получает токен из ITTOP_TOKEN, системного keyring или через login()."""
    env_token = os.environ.get("ITTOP_TOKEN", "").strip()
    if env_token:
        print("Используется токен из ITTOP_TOKEN.")
        return env_token

    stored_token = secrets.get_access_token(profile)
    if stored_token:
        print(f"Используется токен из системного хранилища (профиль '{profile}').")
        return stored_token

    login = os.environ.get("ITTOP_LOGIN", "").strip()
    password = os.environ.get("ITTOP_PASSWORD", "").strip()
    app_key = os.environ.get("ITTOP_APP_KEY", "").strip() or (secrets.get_application_key() or "")

    if not (login and password):
        print(
            "\nТокен не найден в keyring, а ITTOP_LOGIN/ITTOP_PASSWORD не заданы.\n"
            "Укажите их в окружении/.env (или ITTOP_TOKEN) для первичного входа."
        )
        return None

    if not app_key:
        print(f"\nПолучение application_key с {settings.origin_url} ...")
        app_key = await client.fetch_application_key()
        secrets.set_application_key(app_key)
        print("application_key сохранён в системное хранилище.")

    print(f"\nАвторизация -> POST {settings.api_base_url}{endpoints.AUTH_LOGIN} ...")
    auth = await client.login(login, password, app_key)
    secrets.set_access_token(auth.access_token, profile=profile)
    print(f"Авторизация успешна, токен сохранён в keyring (профиль '{profile}').")
    return auth.access_token


async def call_and_print(spec: EndpointSpec, client: JournalApiClient, target_date: str) -> None:
    name, caller, http_method, url_template, desc = spec
    url = url_template.format(date=target_date) if "{date}" in url_template else url_template
    print(f"\n>>> {name} ({desc})")
    print(f"    {http_method} {url}")
    try:
        result = await caller(client, target_date)
    except JournalApiError as exc:
        print(f"    Ошибка: {exc}")
        return
    print("    Ответ:")
    print(json.dumps(result, ensure_ascii=False, indent=2))


async def run_interactive(client: JournalApiClient, target_date: str) -> None:
    while True:
        print("\nВыберите действие:")
        print(f"  1-{len(ENDPOINTS)} : вызвать метод по номеру")
        print("  a   : вызвать все методы")
        print("  l   : показать список методов и URL")
        print("  q   : выход")
        choice = input("> ").strip().lower()

        if choice == "q":
            break
        if choice == "l":
            print_methods_table()
            continue
        if choice == "a":
            for spec in ENDPOINTS:
                await call_and_print(spec, client, target_date)
            continue
        if choice.isdigit():
            idx = int(choice)
            if 1 <= idx <= len(ENDPOINTS):
                await call_and_print(ENDPOINTS[idx - 1], client, target_date)
                continue
        print("Неизвестная команда.")


async def async_main() -> int:
    parser = argparse.ArgumentParser(description="Консоль проверки методов Journal Desktop")
    parser.add_argument("--list", action="store_true", help="Показать только методы и URL")
    parser.add_argument("--all", action="store_true", help="Выполнить все GET-методы")
    parser.add_argument("--method", help="Выполнить один метод по имени (например, get_user_info)")
    parser.add_argument("--profile", default="default", help="Имя профиля в keyring")
    parser.add_argument(
        "--date",
        default=os.environ.get("ITTOP_DATE", "").strip() or dt_date.today().isoformat(),
        help="Дата для get_schedule (YYYY-MM-DD)",
    )
    args = parser.parse_args()

    print_methods_table()
    if args.list:
        return 0

    secrets = SecretStorage()
    async with JournalApiClient() as client:
        try:
            token = await resolve_token(client, secrets, args.profile)
        except JournalApiError as exc:
            print(f"Ошибка авторизации: {exc}")
            return 1
        if not token:
            return 1
        client.set_token(token)

        if args.method:
            matches = [spec for spec in ENDPOINTS if spec[0] == args.method]
            if not matches:
                print(f"Метод '{args.method}' не найден.")
                return 2
            await call_and_print(matches[0], client, args.date)
            return 0

        if args.all:
            for spec in ENDPOINTS:
                await call_and_print(spec, client, args.date)
            return 0

        await run_interactive(client, args.date)
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    return asyncio.run(async_main())


if __name__ == "__main__":
    raise SystemExit(main())
