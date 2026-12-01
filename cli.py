"""Простая консоль для просмотра методов SDK, целевых URL и ответов API дневника."""

import argparse
import json
import os
import re
import sys
from datetime import date as dt_date
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests
import ittopjournal
from ittopjournal import config


EndpointSpec = Tuple[str, Callable[..., Any], str, str, str]

ENDPOINTS: List[EndpointSpec] = [
    (
        "get_user_info",
        ittopjournal.get_user_info,
        "GET",
        config.USER_INFO,
        "Информация о студенте",
    ),
    (
        "get_schedule",
        ittopjournal.get_schedule,
        "GET",
        config.SCHEDULE_URL,
        "Расписание на дату (YYYY-MM-DD)",
    ),
    (
        "get_student_visits_info",
        ittopjournal.get_student_visits_info,
        "GET",
        config.STUDENT_VISITS,
        "Посещения и оценки",
    ),
    (
        "get_metric_grade_info",
        ittopjournal.get_metric_grade_info,
        "GET",
        config.METRIC_GRADE,
        "Средний балл",
    ),
    (
        "get_metric_attendance_info",
        ittopjournal.get_metric_attendance_info,
        "GET",
        config.METRIC_ATTENDANCE,
        "Процент посещаемости",
    ),
    (
        "get_evaluation_lessons",
        ittopjournal.get_evaluation_lessons,
        "GET",
        config.EVALUATION_LESSONS_LIST,
        "Пары, которые нужно оценить",
    ),
    (
        "get_feedback_info",
        ittopjournal.get_feedback_info,
        "GET",
        config.FEEDBACK_INFO,
        "Отзывы преподавателей",
    ),
    (
        "get_rating_group_info",
        ittopjournal.get_rating_group_info,
        "GET",
        config.RATING_GROUP,
        "Рейтинг группы",
    ),
    (
        "get_rating_stream_info",
        ittopjournal.get_rating_stream_info,
        "GET",
        config.RATING_STREAM,
        "Рейтинг потока",
    ),
]


def load_dotenv(env_path: Path) -> None:
    """Загружает пары KEY=VALUE из .env в os.environ, если переменная ещё не задана."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def print_methods_table() -> None:
    """Выводит таблицу доступных методов, HTTP-методов и целевых URL."""
    print("\n=== Методы дневника и целевые URL ===")
    print(f"AUTH: get_token(login, password, application_key) -> POST {config.AUTH_URL}")
    print("-" * 90)
    for idx, (name, _, http_method, url, desc) in enumerate(ENDPOINTS, start=1):
        print(f"{idx:>2}. {name:<28} {http_method:<4} {url}")
        print(f"    {desc}")
    print("-" * 90)


def save_env_value(env_path: Path, key: str, value: str) -> None:
    """Обновляет или добавляет переменную KEY=VALUE в .env."""
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.is_file() else []
    updated = False
    new_lines: List[str] = []
    for line in lines:
        if line.strip().startswith(f"{key}="):
            new_lines.append(f"{key}={value}")
            updated = True
        else:
            new_lines.append(line)
    if not updated:
        new_lines.append(f"{key}={value}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


def fetch_application_key() -> Optional[str]:
    """Автоматически извлекает application_key из фронтенда journal.top-academy.ru."""
    try:
        page = requests.get(config.ORIGIN, timeout=15)
        page.raise_for_status()
        scripts = re.findall(r'<script[^>]+src=["\']([^"\']*app\.[^"\']+\.js)["\']', page.text)
        if not scripts:
            return None
        app_js_url = scripts[0] if scripts[0].startswith("http") else f"{config.ORIGIN}{scripts[0]}"
        bundle = requests.get(app_js_url, timeout=20)
        bundle.raise_for_status()
        match = re.search(r'AuthModel\("([a-fA-F0-9]{32,128})"\)', bundle.text)
        return match.group(1) if match else None
    except Exception as exc:
        print(f"Не удалось автоматически получить application_key: {exc}")
        return None


def resolve_token(env_path: Path) -> Optional[str]:
    """Получает токен из ITTOP_TOKEN или через get_token по данным из .env."""
    token = os.environ.get("ITTOP_TOKEN", "").strip()
    if token:
        print("Используется токен из ITTOP_TOKEN.")
        return token

    login = os.environ.get("ITTOP_LOGIN", "").strip()
    password = os.environ.get("ITTOP_PASSWORD", "").strip()
    app_key = os.environ.get("ITTOP_APP_KEY", "").strip()

    if not (login and password):
        print(
            "\nНе заданы логин и пароль. Заполните ITTOP_LOGIN и ITTOP_PASSWORD в .env "
            "(или укажите ITTOP_TOKEN) и запустите снова."
        )
        return None

    if not app_key:
        print(f"\nITTOP_APP_KEY не задан — пробую получить автоматически с {config.ORIGIN} ...")
        app_key = fetch_application_key() or ""
        if not app_key:
            print("Не удалось получить ITTOP_APP_KEY автоматически. Укажите его в .env вручную.")
            return None
        os.environ["ITTOP_APP_KEY"] = app_key
        save_env_value(env_path, "ITTOP_APP_KEY", app_key)
        print("ITTOP_APP_KEY успешно получен и сохранён в .env.")

    print(f"\nАвторизация -> POST {config.AUTH_URL} ...")
    token = ittopjournal.get_token(login, password, app_key)
    if not token:
        print("Не удалось получить токен. Проверьте логин, пароль и ITTOP_APP_KEY в .env.")
        return None

    print("Авторизация успешна, токен получен.")
    return token


def call_and_print(spec: EndpointSpec, token: str, target_date: str) -> None:
    """Вызывает один метод SDK и печатает URL и отформатированный JSON-ответ."""
    name, func, http_method, url_template, desc = spec
    url = url_template.format(date=target_date) if "{date}" in url_template else url_template

    print(f"\n>>> {name} ({desc})")
    print(f"    {http_method} {url}")
    result = func(token, date=target_date) if name == "get_schedule" else func(token)
    print("    Ответ:")
    print(json.dumps(result, ensure_ascii=False, indent=2))


def run_interactive(token: str, target_date: str) -> None:
    """Простой консольный цикл выбора методов."""
    while True:
        print("\nВыберите действие:")
        print("  1-9 : вызвать метод по номеру")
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
                call_and_print(spec, token, target_date)
            continue
        if choice.isdigit():
            idx = int(choice)
            if 1 <= idx <= len(ENDPOINTS):
                call_and_print(ENDPOINTS[idx - 1], token, target_date)
                continue
        print("Неизвестная команда.")


def main() -> int:
    """Точка входа консольной утилиты."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    env_path = Path(__file__).resolve().parent / ".env"
    load_dotenv(env_path)

    parser = argparse.ArgumentParser(description="Консоль проверки методов ittopjournal")
    parser.add_argument("--list", action="store_true", help="Показать только методы и URL")
    parser.add_argument("--all", action="store_true", help="Выполнить все GET-методы")
    parser.add_argument("--method", help="Выполнить один метод по имени (например, get_user_info)")
    parser.add_argument(
        "--date",
        default=os.environ.get("ITTOP_DATE", "").strip() or dt_date.today().isoformat(),
        help="Дата для get_schedule (YYYY-MM-DD)",
    )
    args = parser.parse_args()

    print_methods_table()
    if args.list:
        return 0

    token = resolve_token(env_path)
    if not token:
        return 1

    if args.method:
        matches = [spec for spec in ENDPOINTS if spec[0] == args.method]
        if not matches:
            print(f"Метод '{args.method}' не найден.")
            return 2
        call_and_print(matches[0], token, args.date)
        return 0

    if args.all:
        for spec in ENDPOINTS:
            call_and_print(spec, token, args.date)
        return 0

    run_interactive(token, args.date)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
