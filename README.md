# AI Сварка — backend

FastAPI-бэкенд (база знаний), собранный на основе кода open-webui.
Загрузка файла → извлечение текста → запись векторов в Qdrant.

## Запуск (локально)

### 1. Поднять зависимости (Postgres + Qdrant)

    docker compose -f docker-compose.deps.yml up -d

`docker-compose.deps.yml` — потомок `docker-compose-quadrant.yml`: те же Postgres
(`owui`/`openwebui`) и Qdrant, те же bind-каталоги `./pgdata` / `./qdrant_data`,
т.е. **та же общая БД**, куда пишет open-webui-форк (см. CLAUDE.md, «Project
direction»). Postgres — на `localhost:5432`, Qdrant — на `localhost:6333`. Порты
и имена контейнеров общие с open-webui-стеками — не запускайте их одновременно.

### 2. Настроить окружение

    cp .env.example .env

По умолчанию `.env` указывает на общую open-webui БД (совпадает с
`docker-compose.deps.yml`) и на её Qdrant-коллекции (`QDRANT_COLLECTION_PREFIX=open-webui`).
Так приложение читает данные, созданные через UI open-webui. Для чистой
app-owned БД есть закомментированный вариант (`alfglb`/`alfglb`).

Эмбеддинги по умолчанию — `local` (детерминированный, офлайн, без внешних
сервисов). Он **не** векторно-совместим с MiniLM-векторами open-webui: список
файлов и извлечённый текст читаются нормально, но не делайте POST/DELETE в общие
`open-webui_*` коллекции с этим эмбеддером. Для реального поиска поставьте
`RAG_EMBEDDING_ENGINE=openai` (+ `RAG_EMBEDDING_MODEL` / `RAG_EMBEDDING_DIMENSION`).

### 3. Запустить приложение

    uv run uvicorn app.main:app --reload --app-dir backend --port 8000

Таблицы БД создаются автоматически при старте. Приложение — на
http://localhost:8000 (Swagger — http://localhost:8000/docs).

> На Windows флаг `--reload` обязателен: psycopg (async) не работает на
> ProactorEventLoop, а uvicorn в одиночном процессе принудительно его включает.
> С `--reload` воркер запускается в подпроцессе с нужным SelectorEventLoop.
> На macOS/Linux флаг не обязателен (но удобен при разработке).

## Проверка через Swagger

Откройте http://localhost:8000/docs — роуты `files`:

- **POST `/files/`** — загрузить файл (лучше `.txt` / `.md`): текст извлекается,
  бьётся на чанки и пишется в Qdrant в коллекцию `file-{id}`.
- **GET `/files/`** — список файлов.
- **GET `/files/{file_id}`** — карточка файла (в `data.content` — извлечённый
  текст, в `data.chunks` — число векторов).
- **GET `/files/search?filename=...`** — поиск файлов по имени (glob, например
  `*.pdf`) через ORM по таблице `file` — как в open-webui. `content=false`
  убирает извлечённый текст из ответа.
- **DELETE `/files/{file_id}`** — удалить файл и его векторы.

> Аутентификация пока замокана: все запросы выполняются от фиксированного
> dev-пользователя (см. `backend/app/auth.py`).
