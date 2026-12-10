from core.uniqueness import highest_similarity, similarity


def test_exact_duplicate_scores_one():
    text = "Реализован класс UserService с валидацией email и тестами pytest"
    assert similarity(text, text) == 1.0


def test_unrelated_answers_have_low_similarity():
    a = "Вычислена производная функции и найдены точки экстремума"
    b = "Настроен Docker Compose для PostgreSQL и Redis с healthcheck"
    assert similarity(a, b) < 0.25


def test_highest_similarity_returns_matching_answer():
    history = [
        "Первый ответ по истории про реформы XIX века",
        "Создан REST API на FastAPI с проверкой SQLAlchemy и SQLite",
    ]
    score, match = highest_similarity(
        "Создан REST API на FastAPI и подключена база данных SQLite через SQLAlchemy",
        history,
    )
    assert score > 0.35
    assert match == history[1]
