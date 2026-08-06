# AI Сварка — backend

## Запуск (локально)

Зависимости уже описаны в `pyproject.toml` — `uv` подтянет их автоматически.

    uv run uvicorn app.main:app --reload --app-dir backend --port 8000

Приложение будет доступно на http://localhost:8000
