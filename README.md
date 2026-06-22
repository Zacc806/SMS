# Atamura SMS — уведомления об оплате эксплуатационных расходов

Система автоматических SMS-напоминаний жителям ЖК (3 этапа: напоминание → повтор →
уведомление о судебном взыскании). ТЗ: `docs/tz-sms-v2.md`.

Ключевая модель: данных об оплатах нет — оператор загружает **свежий Excel-список
должников перед каждым этапом** (телефон + объект), система валидирует, шлёт через
Mobizon.kz с тихими часами/ретраями и ведёт журнал со статусами доставки.

## Структура

- `backend/` — FastAPI + SQLAlchemy 2 async + Postgres, in-process воркер-диспетчер
- `frontend/` — React 19 + Vite SPA (кампании, шаблоны, журнал, отчёты, настройки)
- `deploy/` — systemd unit, Caddy site block, cron-бэкап
- `scripts/` — `deploy.sh` (build → rsync → migrate → restart), `server_setup.md`
- `docs/` — ТЗ v2.0 (md + docx)

## Разработка

```bash
# Postgres для тестов
docker run -d --name sms-test-pg -e POSTGRES_PASSWORD=test \
  -e POSTGRES_DB=atamura_sms_test -p 54329:5432 postgres:16-alpine

cd backend
uv sync
uv run pytest          # 102 теста (unit + integration на живом Postgres)
uv run mypy && uv run ruff check .

cd ../frontend
npm install
npm test && npm run build
npm run dev            # proxy /api -> 127.0.0.1:8000
```

Запуск бэкенда локально:

```bash
cd backend
DATABASE_URL=postgresql+asyncpg://postgres:test@127.0.0.1:54329/sms_dev \
  uv run alembic upgrade head
uv run python -m app.cli create-admin --login admin --password '...' --name 'Админ'
uv run uvicorn app.main:app --port 8000
```

## Гарантии корректности

- `messages UNIQUE(stage_id, phone)` — одно сообщение этапа на номер, физически.
- Диспетчер коммитит `sending` до HTTP-вызова; после рестарта зависшие строки
  уходят в `in_doubt` и сверяются с провайдером (`Message/List`) — двойной отправки
  нет даже после краха между commit и ответом API.
- Dry-run по умолчанию: полный цикл без денег; выключается админом в настройках.
- Тихие часы 09:00–20:00 Алматы, ретраи 1/2/4/8/16 мин, авто-стоп при системных
  ошибках провайдера (ключ/баланс) с баннером администратору.

## Деплой (Docker)

Прод: `sms.atamuragroup.kz` → корпоративный Yandex-сервер `94.131.95.63` (зона kz1), весь стек в
**Docker** (`deploy/docker-compose.yml`, проект `atamura-sms`):

- **db** — `postgres:16-alpine`, том `sms-db-data` (127.0.0.1:5434).
- **api** — образ из `backend/Dockerfile` (uv, non-root, `alembic upgrade` + uvicorn, 1 worker), healthcheck.
- **web** — `deploy/web.Dockerfile` (multi-stage: сборка SPA → nginx, отдаёт статику + проксирует `/api`), 127.0.0.1:8088.

Хост-nginx (TLS, certbot/авто-продление) проксирует `sms.atamuragroup.kz` → `127.0.0.1:8088`.

Деплой/обновление:
```sh
cd deploy && sudo docker compose up -d --build
```
Перед первым стартом — `deploy/.env` (`DB_PASSWORD=...`) и `deploy/api.env` (`DATABASE_URL`,
`MOBIZON_API_KEY`, `SMS_FORCE_DRY_RUN`, …). Бэкап — `/etc/cron.d/atamura-sms-backup` (nightly
`docker exec … pg_dump`, 14 дней). Контрагентский `.157` и старый Hoster.KZ `.193` выведены.

Легаси (выведенные серверы, не .63): `scripts/deploy.sh`, `deploy/Caddyfile.sms`,
`deploy/atamura-sms.{service,nginx}`, `scripts/server_setup.md`.

Чеклист боевого запуска (вне кода): аккаунт Mobizon + баланс, alpha-name на модерацию,
IP сервера в allowlist ключа, юрист утверждает текст этапа 3, после первой живой
отправки сверить строки статусов с `FINAL_STATUS_MAP` в `domain/status_poll.py`.
